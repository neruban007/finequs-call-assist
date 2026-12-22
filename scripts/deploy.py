"""First deployment only. Run from the repository root after AWS approval."""
import argparse
import base64
import getpass
import hashlib
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

import boto3

from backend.seed import seed
from backend.storage import Dynamo

STACK = "finequs-call-assist"
REGION = "ap-south-1"
PROFILE = "finequs-deployer"
ARCHIVE = Path(".aws-sam/release.zip")


def parameters(mode, model):
    pin = getpass.getpass("Application PIN (6-128 digits): ")
    if not re.fullmatch("[0-9]{6,128}", pin):
        raise SystemExit("Invalid PIN format")
    key = getpass.getpass("Gemini API key: ").strip() if mode == "real" else ""
    if mode == "real" and not key:
        raise SystemExit("Real mode requires an API key")
    values = dict(AppPin=pin, SessionSecret=secrets.token_urlsafe(48),
                  AiMode=mode, GeminiModel=model, GeminiApiKey=key)
    return [dict(ParameterKey=name, ParameterValue=value) for name, value in values.items()]


def deploy(args):
    with ZipFile(ARCHIVE) as bundle:
        for name in ("frontend/dist/index.html", "backend/main.py", "backend/api.py"):
            if bundle.read(name) != Path(name).read_bytes():
                raise SystemExit("Rebuild the deployment ZIP first")
    body = Path("template.yaml").read_text(encoding="utf-8")
    if body.count("CodeUri: .aws-sam/release.zip") != 1:
        raise SystemExit("Unexpected template CodeUri")
    digest = hashlib.sha256(ARCHIVE.read_bytes())
    key = f"{STACK}/{digest.hexdigest()}.zip"
    s3 = boto3.client("s3")
    if args.reuse_upload:
        metadata = s3.head_object(Bucket=args.bucket, Key=key, ChecksumMode="ENABLED")
        if metadata.get("ChecksumSHA256") != base64.b64encode(digest.digest()).decode():
            raise SystemExit("S3 release checksum mismatch. Deployment stopped.")
    params = parameters(args.mode, args.model)
    if not args.reuse_upload:
        with ARCHIVE.open("rb") as stream:
            s3.put_object(Bucket=args.bucket, Key=key, Body=stream, ChecksumAlgorithm="SHA256")
    body = body.replace("CodeUri: .aws-sam/release.zip", f"CodeUri: s3://{args.bucket}/{key}")
    cfn = boto3.client("cloudformation")
    cfn.create_stack(StackName=STACK, TemplateBody=body, Parameters=params,
                     Capabilities=["CAPABILITY_NAMED_IAM", "CAPABILITY_AUTO_EXPAND"])
    cfn.get_waiter("stack_create_complete").wait(StackName=STACK)


def seed_stack():
    stack = boto3.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"][0]
    if stack["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE"):
        raise SystemExit("Stack is not ready")
    outputs = {item["OutputKey"]: item["OutputValue"] for item in stack["Outputs"]}
    store = Dynamo(outputs["LeadsTable"], outputs["CallsTable"])
    seed(store, datetime.now(UTC))
    print(f"{len(store.leads())} leads. Open {outputs['ApplicationUrl']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group(required=True)
    operation.add_argument("--bucket", help="Existing private artifact bucket in ap-south-1")
    operation.add_argument("--seed-only", action="store_true", help="Resume after stack creation")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    parser.add_argument("--reuse-upload", action="store_true", help="Verify and reuse an uploaded release ZIP")
    parser.add_argument("--model", default="gemini-3.6-flash")
    args = parser.parse_args()
    boto3.setup_default_session(profile_name=PROFILE, region_name=REGION)
    if args.bucket:
        if not re.fullmatch("[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", args.bucket):
            raise SystemExit("Invalid bucket name")
        deploy(args)
    seed_stack()
