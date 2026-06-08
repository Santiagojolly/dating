import os
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from uuid import uuid4

# Try to read AWS config from env
AWS_ACCESS_KEY_ID = os.environ.get("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.environ.get("AWS_SECRET_ACCESS_KEY")
AWS_S3_BUCKET = os.environ.get("AWS_S3_BUCKET")
AWS_REGION = os.environ.get("AWS_REGION", "us-east-1")

s3_client = None

if AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY and AWS_S3_BUCKET:
    try:
        s3_client = boto3.client(
            "s3",
            aws_access_key_id=AWS_ACCESS_KEY_ID,
            aws_secret_access_key=AWS_SECRET_ACCESS_KEY,
            region_name=AWS_REGION
        )
    except Exception:
        s3_client = None


def upload_fileobj(fileobj, filename=None, public=True):
    """Upload a file-like object to S3. If S3 is not configured, save locally to static/uploads.

    Returns the public URL to the uploaded file.
    """
    if filename is None:
        filename = str(uuid4())

    # prefer S3 when configured
    if s3_client:
        try:
            key = f"memes/{filename}"
            s3_client.upload_fileobj(fileobj, AWS_S3_BUCKET, key)
            url = f"https://{AWS_S3_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{key}"
            return url
        except (BotoCoreError, ClientError):
            pass

    # fallback: save locally
    uploads_dir = os.path.join(os.path.dirname(__file__), "static", "uploads")
    os.makedirs(uploads_dir, exist_ok=True)
    local_path = os.path.join(uploads_dir, filename)
    with open(local_path, "wb") as f:
        fileobj.seek(0)
        f.write(fileobj.read())

    return f"/static/uploads/{filename}"
