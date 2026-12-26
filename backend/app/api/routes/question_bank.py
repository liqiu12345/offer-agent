from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.api.deps import get_current_user
from app.services.question_bank_service import QuestionBankService


router = APIRouter(prefix="/question-bank", tags=["question-bank"])
service = QuestionBankService()


@router.get("")
def list_question_bank(role: str, current_user: dict = Depends(get_current_user)) -> dict:
    return service.list_items(current_user["id"], role)


@router.post("")
async def import_question_bank(
    role: str = Form(...),
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
) -> dict:
    content = await file.read()
    return service.import_file(
        user_id=current_user["id"],
        role=role,
        filename=file.filename or "questions.txt",
        content=content,
    )


@router.delete("/{item_id}")
def delete_question_bank_item(item_id: str, current_user: dict = Depends(get_current_user)) -> dict[str, bool]:
    service.delete_item(current_user["id"], item_id)
    return {"ok": True}
