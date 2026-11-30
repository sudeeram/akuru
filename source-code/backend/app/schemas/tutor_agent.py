from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.tutor_sources import TutorCitation
from app.schemas.tutor_past_papers import PastPaperChatState


TeachingMode = Literal[
    "explanation", "questions", "guided_practice", "socratic_practice",
    "revision", "exam_technique", "french_conversation",
]


class TutorAgentTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    teachingMode: TeachingMode | Literal["auto"] = "auto"
    requestKey: str = Field(min_length=8, max_length=100)
    guidedSetRef: str | None = Field(default=None, max_length=80)
    completeGuidedRun: bool = False


class TutorSignalProposal(BaseModel):
    category: Literal["engagement", "confidence", "misconception", "practice_need"]
    observation: str = Field(min_length=1, max_length=300)
    evidenceRefs: list[str] = Field(min_length=1, max_length=8)
    confidence: float = Field(ge=0, le=1)


class TutorProviderOutput(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    citationRefs: list[str] = Field(default_factory=list, max_length=8)
    followUpChoices: list[str] = Field(default_factory=list, max_length=4)
    proposedSignals: list[TutorSignalProposal] = Field(default_factory=list, max_length=6)

    @field_validator("citationRefs", "followUpChoices")
    @classmethod
    def unique_values(cls, values: list[str]):
        return list(dict.fromkeys(value.strip() for value in values if value.strip()))


AnswerBasis = Literal["grounded", "supplementary", "mixed", "clarification", "outside_scope", "uncertain"]


class TutorTeachingOutput(BaseModel):
    answerBasis: AnswerBasis
    groundedContent: str = Field(max_length=6000)
    additionalContent: str = Field(max_length=6000)
    boundaryContent: str = Field(max_length=2000)
    citationRefs: list[str] = Field(max_length=8)
    followUpChoices: list[str] = Field(max_length=4)
    proposedSignals: list[TutorSignalProposal] = Field(max_length=6)


class TutorTeachingSection(BaseModel):
    basis: Literal["grounded", "supplementary"]
    content: str
    citationRefs: list[str] = Field(default_factory=list)


class TutorToolResult(BaseModel):
    name: Literal[
        "learner_context", "next_unit", "approved_source_search", "authorized_source_opening",
        "mastery_summary", "study_plan_context", "guided_practice", "deterministic_media", "past_paper_practice",
    ]
    status: Literal["ready", "evidence_insufficient", "unavailable"]
    summary: str
    evidenceRefs: list[str] = Field(default_factory=list)


class TutorVisual(BaseModel):
    title: str
    altText: str
    visualType: Literal["official_source", "explanatory"]
    kind: str
    contentUrl: str | None = None
    readableFallback: str
    equation: str | None = None
    sourceLabel: str
    provenance: dict
    sourceRefs: list[str] = Field(default_factory=list)


class TutorTopicMatch(BaseModel):
    topicRef: str
    topicCode: str
    topicTitle: str
    groupCode: str
    groupTitle: str
    textbookTitle: str
    contentVersion: int
    pageReference: str
    excerpt: str
    active: bool


from app.schemas.tutor_question_sets import TutorQuestionSetState


class TutorAgentTurnResponse(BaseModel):
    practiceSet: TutorQuestionSetState | None = None
    topicMatches: list[TutorTopicMatch] = Field(default_factory=list)
    answerBasis: AnswerBasis | None = None
    teachingSections: list[TutorTeachingSection] = Field(default_factory=list)
    retrievalProvenance: dict = Field(default_factory=dict)
    pastPaper: PastPaperChatState | None = None
    operationRef: str
    turnRef: str
    content: str
    teachingMode: TeachingMode
    citations: list[TutorCitation] = Field(default_factory=list)
    followUpChoices: list[str] = Field(default_factory=list)
    toolResults: list[TutorToolResult] = Field(default_factory=list)
    visuals: list[TutorVisual] = Field(default_factory=list)
    proposedSignals: list[TutorSignalProposal] = Field(default_factory=list)
    provider: str
    model: str
    promptName: str
    promptVersion: str
