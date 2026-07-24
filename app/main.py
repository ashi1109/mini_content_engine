import shutil
from pathlib import Path

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.models import GenerationJob
from app.services import (
    create_mock_generated_image,
    generate_product_prompt,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOAD_DIR = STATIC_DIR / "uploads"
GENERATED_DIR = STATIC_DIR / "generated"

UPLOAD_DIR.mkdir(
    parents=True,
    exist_ok=True,
)
GENERATED_DIR.mkdir(
    parents=True,
    exist_ok=True,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="GlitrAI Mini Content Engine",
    description=(
        "A small product content-generation service with "
        "persistent background jobs."
    ),
    version="1.0.0",
)

app.mount(
    "/static",
    StaticFiles(directory=STATIC_DIR),
    name="static",
)

templates = Jinja2Templates(
    directory=BASE_DIR / "templates",
)

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


def serialize_job(job: GenerationJob) -> dict:
    return {
        "id": job.id,
        "product_name": job.product_name,
        "description": job.description,
        "status": job.status,
        "generated_prompt": job.generated_prompt,
        "input_image_url": (
            f"/static/uploads/{Path(job.input_image_path).name}"
            if job.input_image_path
            else None
        ),
        "result_image_url": (
            f"/static/generated/{Path(job.result_image_path).name}"
            if job.result_image_path
            else None
        ),
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
    }


def process_generation(job_id: str) -> None:
    db = SessionLocal()

    try:
        job = (
            db.query(GenerationJob)
            .filter(GenerationJob.id == job_id)
            .first()
        )

        if job is None:
            return

        job.status = "processing"
        db.commit()

        generated_prompt = generate_product_prompt(
            product_name=job.product_name,
            description=job.description,
        )

        job.generated_prompt = generated_prompt
        db.commit()

        output_path = GENERATED_DIR / f"{job.id}.jpg"

        create_mock_generated_image(
            input_image_path=job.input_image_path,
            output_image_path=str(output_path),
            prompt=generated_prompt,
        )

        job.result_image_path = str(output_path)
        job.status = "completed"
        job.error_message = None
        db.commit()

    except Exception as exc:
        db.rollback()

        job = (
            db.query(GenerationJob)
            .filter(GenerationJob.id == job_id)
            .first()
        )

        if job:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()

    finally:
        db.close()


@app.get("/", response_class=HTMLResponse)
def home(
    request: Request,
):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )


@app.get("/health")
def health(
    db: Session = Depends(get_db),
):
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Database unavailable: {exc}",
        ) from exc


@app.post(
    "/generate",
    status_code=202,
)
async def generate_content(
    background_tasks: BackgroundTasks,
    product_name: str = Form(...),
    description: str = Form(...),
    product_image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    product_name = product_name.strip()
    description = description.strip()

    if not product_name:
        raise HTTPException(
            status_code=400,
            detail="Product name is required.",
        )

    if not description:
        raise HTTPException(
            status_code=400,
            detail="Product description is required.",
        )

    if product_image.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Upload a JPG, PNG or WebP image.",
        )

    extension = Path(
        product_image.filename or "product.jpg",
    ).suffix.lower()

    if extension not in {
        ".jpg",
        ".jpeg",
        ".png",
        ".webp",
    }:
        extension = ".jpg"

    job = GenerationJob(
        product_name=product_name,
        description=description,
        input_image_path="temporary",
        status="pending",
    )

    db.add(job)
    db.commit()
    db.refresh(job)

    upload_path = UPLOAD_DIR / f"{job.id}{extension}"

    try:
        with upload_path.open("wb") as destination:
            shutil.copyfileobj(
                product_image.file,
                destination,
            )

        job.input_image_path = str(upload_path)
        db.commit()

    except Exception as exc:
        db.delete(job)
        db.commit()

        raise HTTPException(
            status_code=500,
            detail="Unable to save uploaded image.",
        ) from exc

    background_tasks.add_task(
        process_generation,
        job.id,
    )

    return {
        "job_id": job.id,
        "status": job.status,
    }


@app.get("/jobs")
def list_jobs(
    db: Session = Depends(get_db),
):
    jobs = (
        db.query(GenerationJob)
        .order_by(GenerationJob.created_at.desc())
        .limit(50)
        .all()
    )

    return [
        serialize_job(job)
        for job in jobs
    ]


@app.get("/jobs/{job_id}")
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
):
    job = (
        db.query(GenerationJob)
        .filter(GenerationJob.id == job_id)
        .first()
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Job not found.",
        )

    return serialize_job(job)