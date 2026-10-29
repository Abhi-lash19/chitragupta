// Named aliases over the OpenAPI-generated contract. Never edit schema.gen.ts by hand.
import type { components, operations } from "./schema.gen";

type Schemas = components["schemas"];

export type Health = Schemas["Health"];
export type SessionState = Schemas["SessionState"];
export type ItemSummary = Schemas["ItemSummary"];
export type ItemPage = Schemas["ItemPage"];
export type ItemDetail = Schemas["ItemDetail"];
export type Media = Schemas["Media"];
export type SessionRequest = Schemas["SessionRequest"];
export type Annotation = Schemas["Annotation"];
export type AnnotationUpdate = Schemas["AnnotationUpdate"];
export type RevisionSummary = Schemas["RevisionSummary"];
export type RevisionList = Schemas["RevisionList"];
export type RevisionDetail = Schemas["RevisionDetail"];
export type CurrentRevisionRequest = Schemas["CurrentRevisionRequest"];
export type Provenance = Schemas["Provenance"];
export type Observation = Schemas["Observation"];
export type RemovalState = Schemas["RemovalState"];
export type ImportPreview = Schemas["ImportPreview"];
export type ImportRun = Schemas["ImportRun"];
export type ImportRunPage = Schemas["ImportRunPage"];
export type ImportRunDetail = Schemas["ImportRunDetail"];
export type RecordOutcome = Schemas["RecordOutcome"];
export type ErasurePreview = Schemas["ErasurePreview"];
export type ErasureRequest = Schemas["ErasureRequest"];
export type ErasureResult = Schemas["ErasureResult"];
export type ErrorCode = Schemas["ErrorDetail"]["code"];
export type Intent = NonNullable<ItemSummary["intent"]>;
export type WorkflowState = ItemSummary["workflow_state"];

export type ListQuery = NonNullable<operations["listItems"]["parameters"]["query"]>;
export type SearchQuery = NonNullable<operations["searchItems"]["parameters"]["query"]>;

// Phase 3 M1/M2: learning, knowledge cards, organization and discovery.
export type Learning = Schemas["Learning"];
export type Labels = Schemas["Labels"];
export type CategoryId = Schemas["Category"]["id"];
export type LabelOrigin = Schemas["EffectiveCategory"]["origin"];
export type CategoryOverride = Schemas["CategoryOverride"];
export type CategoryUpdate = Schemas["CategoryUpdate"];
export type CategoryState = Schemas["CategoryState"];
export type Category = Schemas["Category"];
export type CategoryList = Schemas["CategoryList"];
export type Coverage = Schemas["Coverage"];
export type Buckets = Schemas["Buckets"];
export type Policy = Schemas["Policy"];
export type PolicyState = Schemas["PolicyState"];
export type PolicyUpdate = Schemas["PolicyUpdate"];
export type ReconcileResult = Schemas["ReconcileResult"];
export type Batch = Schemas["Batch"];
export type BatchList = Schemas["BatchList"];
export type BatchRequest = Schemas["BatchRequest"];
export type BatchAction = Schemas["BatchControl"]["action"];
export type RunState = Schemas["Run"]["state"];
export type LearningRun = Schemas["Run"];
export type KnowledgeCard = Schemas["Card"];
export type CardList = Schemas["CardList"];
export type CardClaim = Schemas["CardClaim"];
export type CitationSpan = Schemas["CitationSpan"];
export type Topic = Schemas["Topic"];
export type TopicEntry = Schemas["TopicEntry"];
export type TopicPage = Schemas["TopicPage"];
export type TopicMergeResult = Schemas["TopicMergeResult"];
export type TopicDeleteResult = Schemas["TopicDeleteResult"];
export type TopicItemPage = Schemas["TopicItemPage"];
export type Dashboard = Schemas["Dashboard"];
export type Shelf = Dashboard["shelves"][number];
export type RelatedList = Schemas["RelatedList"];
export type RelatedItem = Schemas["RelatedItem"];

// Phase 3 M3: selected-source lessons, versions, progress and the tutor.
export type Lesson = Schemas["Lesson"];
export type LessonCreate = Schemas["LessonCreate"];
export type LessonList = Schemas["LessonList"];
export type LessonSummary = Schemas["LessonSummary"];
export type LessonSection = Schemas["LessonSection"];
export type LessonSource = Schemas["LessonSource"];
export type LessonVersion = Schemas["LessonVersion"];
export type LessonDepth = Lesson["depth"];
export type SectionKind = LessonSection["kind"];
export type SectionCitation = Schemas["SectionCitation"];
export type SectionProgress = Schemas["SectionProgress"];
export type ProgressState = SectionProgress["state"];
export type ProgressUpdate = Schemas["ProgressUpdate"];
export type SourceSelection = Schemas["SourceSelection"];
export type AuthoredSection = Schemas["AuthoredSection"];
export type QueuedRun = Schemas["QueuedRun"];
export type QueuedRunState = QueuedRun["state"];
export type TutorMessage = Schemas["TutorMessage"];
export type TutorMessageList = Schemas["TutorMessageList"];
export type TutorAction = Schemas["TutorTurn"]["action"];
export type TurnAccepted = Schemas["TurnAccepted"];

// Phase 3 M4: automatic non-sensitive personal memory under four independent settings.
export type MemorySettings = Schemas["MemorySettings"];
export type MemorySettingsUpdate = Schemas["MemorySettingsUpdate"];
export type MemoryEntry = Schemas["MemoryEntry"];
export type MemoryList = Schemas["MemoryList"];
export type MemoryAction = Schemas["MemoryUpdate"]["action"];
export type MemoryUpdateResult = Schemas["MemoryUpdateResult"];
