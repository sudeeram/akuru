import uuid
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


class FormativePoint(BaseModel):
    model_config = ConfigDict(extra='forbid')
    code: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=1500)


class GeneratedPracticeItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    prompt: str = Field(min_length=10, max_length=2500)
    marks: int = Field(ge=1, le=6)
    markingPoints: list[FormativePoint] = Field(min_length=1, max_length=8)
    suggestedAnswer: str = Field(min_length=10, max_length=2500)
    topicRefs: list[str] = Field(min_length=1, max_length=4)
    difficulty: Literal['easy', 'medium', 'difficult']
    requiresVisual: bool


class GeneratedPracticeCheck(BaseModel):
    model_config = ConfigDict(extra='forbid')
    scientificallyCorrect: bool
    solvableFromQuestion: bool
    rubricConsistent: bool
    topicGrounded: bool
    originalWording: bool
    reason: str = Field(max_length=1200)


class FormativeMatch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    pointId: str = Field(min_length=1, max_length=80)
    matched: bool
    evidence: str = Field(max_length=2000)
    reason: str = Field(min_length=1, max_length=1500)


class FormativeFeedback(BaseModel):
    model_config = ConfigDict(extra='forbid')
    matches: list[FormativeMatch] = Field(max_length=100)
    correctPoints: list[str] = Field(max_length=12)
    mistakes: list[str] = Field(max_length=12)
    omissions: list[str] = Field(max_length=12)
    improvedAnswer: str = Field(min_length=1, max_length=5000)
    explanation: str = Field(min_length=1, max_length=4000)
    uncertainty: str = Field(max_length=1500)


class GuidedAttemptReward(BaseModel):
    stars: float | None
    xp: int


class TutorQuestionSetState(BaseModel):
    setRef: str
    status: Literal['active', 'completed', 'abandoned']
    sourceKind: Literal['official', 'generated']
    requestedCount: int
    availableCount: int
    position: int
    completedCount: int
    topicTitles: list[str]
    question: dict | None = None
    feedback: dict | None = None
    answer: str | None = None
    reward: GuidedAttemptReward | None = None
    working: dict | None = None
    itemStatus: str
    assisted: bool
    processing: bool = False
    guidedPractice: bool = False
    message: str = ''
    summary: dict = Field(default_factory=dict)

class GuidedPracticeStart(BaseModel):
    releaseId: uuid.UUID
    requestKey: str = Field(min_length=8, max_length=100)


class GuidedPracticeHelp(BaseModel):
    model_config = ConfigDict(extra='forbid')
    guidance: str = Field(min_length=10, max_length=2200)


class GuidedPracticeModelAnswer(BaseModel):
    model_config = ConfigDict(extra='forbid')
    answer: str | None = Field(min_length=1, max_length=2400)


class GuidedPracticeCatalogItem(BaseModel):
    releaseId: uuid.UUID
    paperId: uuid.UUID
    paperTitle: str
    questionLabel: str
    marks: int
    topicRefs: list[str]
    attemptCount: int = 0
    averageStars: float | None = None


class GuidedWorkingSubmission(BaseModel):
    requestKey: str = Field(min_length=8, max_length=100)
    answer: str = Field(default='', max_length=7500)
    filename: str = Field(min_length=1, max_length=255)
    contentType: Literal['image/png', 'image/jpeg', 'application/pdf']
    fileBase64: str = Field(min_length=4, max_length=6_990_508)


class GuidedVisualFeedback(BaseModel):
    model_config = ConfigDict(extra='forbid')
    readable: bool
    correctPoints: list[str] = Field(max_length=12)
    mistakes: list[str] = Field(max_length=12)
    omissions: list[str] = Field(max_length=12)
    improvedAnswer: str = Field(min_length=1, max_length=5000)
    explanation: str = Field(min_length=1, max_length=4000)
    uncertainty: str = Field(max_length=1500)


class GuidedPracticeSessionStart(BaseModel):
    subjectId: str = Field(min_length=1, max_length=80)
    requestKey: str = Field(min_length=8, max_length=100)


class GuidedPracticeSessionResponse(BaseModel):
    sessionRef: str
    subjectId: str
