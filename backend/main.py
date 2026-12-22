from dotenv import load_dotenv
from mangum import Mangum

from .api import create_app

load_dotenv(interpolate=False)
app = create_app()
handler = Mangum(app, lifespan="off")
