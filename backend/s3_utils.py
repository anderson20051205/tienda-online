import boto3
import uuid
from botocore.exceptions import ClientError
import os

S3_BUCKET = os.getenv("S3_BUCKET", "tienda-imagenes-anderson")
S3_REGION = os.getenv("S3_REGION", "us-east-1")

s3_client = boto3.client("s3", region_name=S3_REGION)

def upload_image_to_s3(file_content, filename):
    """Sube una imagen a S3 y retorna la URL"""
    try:
        extension = filename.split('.')[-1].lower()
        unique_filename = f"productos/{uuid.uuid4()}.{extension}"
        
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=unique_filename,
            Body=file_content,
            ContentType=f"image/{extension}"
        )
        
        url = f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{unique_filename}"
        return url
    except ClientError as e:
        print(f"Error subiendo imagen: {e}")
        return None

def delete_image_from_s3(image_url):
    """Elimina una imagen de S3"""
    try:
        if image_url:
            key = image_url.split(f"{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/")[-1]
            s3_client.delete_object(Bucket=S3_BUCKET, Key=key)
        return True
    except ClientError as e:
        print(f"Error eliminando imagen: {e}")
        return False