from fastapi import APIRouter

from app.api.v1 import accounts, ai_accounts, assessments, auth, curriculum, documents, evaluations, flashcards, mastery, official_paper_reviews, operations, questions, retrieval, study_plans, student_textbooks, student_references, textbook_structures, tutoring, weaknesses, media, student_avatar, community


api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(ai_accounts.router)
api_router.include_router(curriculum.router)
api_router.include_router(documents.router)
api_router.include_router(official_paper_reviews.router)
api_router.include_router(textbook_structures.router)
api_router.include_router(student_textbooks.router)
api_router.include_router(student_references.router)
api_router.include_router(questions.router)
api_router.include_router(assessments.router)
api_router.include_router(tutoring.router)
api_router.include_router(mastery.router)
api_router.include_router(weaknesses.router)
api_router.include_router(study_plans.router)
api_router.include_router(retrieval.router)
api_router.include_router(flashcards.router)
api_router.include_router(media.router)
api_router.include_router(evaluations.router)
api_router.include_router(operations.router)

api_router.include_router(student_avatar.router)

api_router.include_router(community.router)

from app.api.v1 import developer_reviews, student_commerce
api_router.include_router(developer_reviews.router)
api_router.include_router(student_commerce.router)

from app.api.v1 import practice_feedback

api_router.include_router(practice_feedback.router)

from app.api.v1 import practice_tutor

api_router.include_router(practice_tutor.router)

from app.api.v1 import shared_practice_help

api_router.include_router(shared_practice_help.router)
