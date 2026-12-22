"""Build a Lambda ZIP from an allowlist, never from a Windows virtual environment."""
import subprocess
import sys
import tempfile
from pathlib import Path
from shutil import copyfile, copytree
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / ".aws-sam"


def build():
    if sys.version_info[:2] != (3, 12):
        raise SystemExit("Run with Python 3.12")
    dist = ROOT / "frontend/dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build frontend/dist first")
    OUTPUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT) as work:
        stage = Path(work) / "stage"
        subprocess.run([
            sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
            "--target", str(stage), "--only-binary=:all:", "--no-compile",
            "--platform", "manylinux_2_34_x86_64", "--platform", "manylinux_2_28_x86_64",
            "--platform", "manylinux2014_x86_64",
            "--platform", "manylinux_2_17_x86_64", "--python-version", "3.12",
            "--implementation", "cp", "--abi", "cp312",
            "-c", str(ROOT / "backend/requirements-dev.txt"),
            "fastapi", "pydantic", "boto3", "mangum", "python-dotenv", "itsdangerous",
            "google-genai", "httpx", "httpx2", "tzdata",
        ], check=True)
        (stage / "backend").mkdir()
        for path in (ROOT / "backend").glob("*.py"):
            copyfile(path, stage / "backend" / path.name)
        copytree(dist, stage / "frontend/dist")
        archive = Path(work) / "release.zip"
        with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
            for path in sorted(stage.rglob("*")):
                if not path.is_file() or path.relative_to(stage).parts[0] in {"bin", "Scripts"}:
                    continue
                if path.suffix.lower() in {".exe", ".pyd", ".dll", ".db", ".key"} or path.name.startswith(".env"):
                    raise SystemExit(f"Unexpected file: {path.name}")
                if path.suffix == ".so":
                    with path.open("rb") as binary:
                        header = binary.read(20)
                    if header[:5] != b"\x7fELF\x02" or header[18:20] != b"\x3e\x00":
                        raise SystemExit(f"Unexpected architecture: {path.name}")
                bundle.write(path, path.relative_to(stage))
        with ZipFile(archive) as bundle:
            size = sum(item.file_size for item in bundle.infolist())
            if size >= 250 * 1024**2 or bundle.testzip():
                raise SystemExit("Invalid or oversized Lambda ZIP")
            print(f"Verified {len(bundle.filelist)} files, {size} bytes uncompressed")
        archive.replace(OUTPUT / "release.zip")


if __name__ == "__main__":
    build()
