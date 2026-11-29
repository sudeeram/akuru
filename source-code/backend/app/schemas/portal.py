from typing import Any, Literal

from pydantic import BaseModel, Field

from app.schemas.auth import UserResponse
from app.schemas.student_avatar import StudentAvatarConfig


class ProgressionResponse(BaseModel):
    grade: str
    term: str


class SubjectCourseResponse(BaseModel):
    level: str
    syllabus: str


class StudentTutorReleaseResponse(BaseModel):
    mode: Literal["none", "pilot", "standing"]
    expiresAt: str | None = None
    expired: bool = False


class StudentResponse(BaseModel):
    courseId: str | None = None
    avatar: StudentAvatarConfig | None = None
    id: str
    username: str
    name: str
    initial: str
    parentId: str
    level: str
    grade: str
    term: str
    progression: list[ProgressionResponse]
    subjects: list[str]
    courses: dict[str, SubjectCourseResponse]
    needsConfiguration: bool
    accountRef: str
    lastLoginAt: str | None = None
    tutorRelease: StudentTutorReleaseResponse | None = None
    pastPaperChatEnabled: bool | None = None


class AccountSummaryResponse(BaseModel):
    id: str
    username: str
    name: str
    role: Literal["parent", "student", "operator"]
    publicRef: str
    lastLoginAt: str | None = None


class SubjectPresentationResponse(BaseModel):
    id: str
    name: str
    symbol: str
    color: str
    topic: str
    topics: list[str]
    course: str


class ProgressionPairResponse(BaseModel):
    grade: str
    term: str


class PortalCatalogResponse(BaseModel):
    courseOnlyEnrolment: bool = False
    courseSubjects: dict[str, list[str]] = Field(default_factory=dict)
    courses: list[str]
    activeCourses: list[str]
    grades: list[str]
    terms: list[str]
    kinds: list[str]
    progressionPairs: list[ProgressionPairResponse]


class DailyXpResponse(BaseModel):
    date: str
    xp: int


class StudentTodayActivityResponse(BaseModel):
    totalXp: int
    dailyXp: list[DailyXpResponse]
    subjectAttempts: dict[str, int]


class PortalStateResponse(BaseModel):
    user: UserResponse
    catalog: PortalCatalogResponse
    accounts: list[AccountSummaryResponse]
    subjects: list[SubjectPresentationResponse]
    students: list[StudentResponse]
    drafts: dict[str, Any] = Field(default_factory=dict)
    questions: list[dict[str, Any]] = Field(default_factory=list)
    attempts: list[dict[str, Any]] = Field(default_factory=list)
    todayActivity: StudentTodayActivityResponse | None = None
    assignments: list[dict[str, Any]] = Field(default_factory=list)
    documents: list[dict[str, Any]] = Field(default_factory=list)
    exams: list[dict[str, Any]] = Field(default_factory=list)
    assessmentBlueprints: list[dict[str, Any]] = Field(default_factory=list)
    officialPapers: list[dict[str, Any]] = Field(default_factory=list)
    reviews: list[dict[str, Any]] = Field(default_factory=list)
    plans: dict[str, Any] = Field(default_factory=dict)
    mastery: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    masteryGroups: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)
    recommendations: dict[str, list[dict[str, Any]]] = Field(default_factory=dict)


class UiFeaturesUserResponse(BaseModel):
    name: str
    role: Literal["admin"]


class UiFeaturesResponse(BaseModel):
    allowed: Literal[True]
    user: UiFeaturesUserResponse
