import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, UploadFile, File, Depends

from azure.storage.blob import BlobServiceClient, ContentSettings

from config import BLOB_CONNECTION_STRING, BLOB_CONTAINER_NAME
from auth_utils import verify_user_access

router = APIRouter(prefix="/users/{user_id}/images", tags=["images"])


def _get_blob_container():
    service = BlobServiceClient.from_connection_string(BLOB_CONNECTION_STRING)
    container = service.get_container_client(BLOB_CONTAINER_NAME)
    try:
        container.get_container_properties()
    except Exception:
        container.create_container()
    return container


@router.post("")
async def upload_image(
    user_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(verify_user_access),
):
    """Upload a plant image. Requires authentication."""
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, and WebP images are supported")

    ext = file.content_type.split("/")[-1]
    if ext == "jpeg":
        ext = "jpg"
    image_id = uuid.uuid4().hex
    blob_name = f"{user_id}/{image_id}.{ext}"

    container = _get_blob_container()
    data = await file.read()
    blob = container.get_blob_client(blob_name)
    blob.upload_blob(
        data,
        overwrite=True,
        content_settings=ContentSettings(content_type=file.content_type),
    )

    return {
        "image_id": image_id,
        "url": blob.url,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
