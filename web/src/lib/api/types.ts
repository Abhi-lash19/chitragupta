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

// Phase 3 M5/M6: user-initiated research sessions with an explicit permission ledger, evidence and reports.
export type ResearchSession = Schemas["Session"];
export type ResearchList = Schemas["SessionList"];
export type ResearchSummary = Schemas["SessionSummary"];
export type ResearchRun = Schemas["ResearchRun"];
export type ResearchSuggestion = Schemas["ResearchSuggestion"];
export type ResearchCreate = Schemas["ResearchCreate"];
export type ResearchResource = Schemas["Resource"];
export type ResourceCreate = Schemas["ResourceCreate"];
export type ResearchPermission = Schemas["Permission"];
export type PermissionAction = Schemas["Grant"]["action"];
export type PermissionGrant = Schemas["Grant"];
export type PermissionUpdate = Schemas["PermissionUpdate"];
export type ResearchFetch = Schemas["Fetch"];
export type FetchResults = Schemas["FetchResults"];
export type ResearchEvidence = Schemas["Evidence"];
export type EvidenceSummary = Schemas["EvidenceSummary"];
export type Assessment = Schemas["Assessment"];
export type AssessmentCreate = Schemas["AssessmentCreate"];
export type AssessmentList = Schemas["AssessmentList"];
export type AssessmentLabel = Assessment["label"];
export type CitationIn = Schemas["CitationIn"];
export type Report = Schemas["Report"];
export type ReportVersion = Schemas["ReportVersion"];
export type ReportReviewIn = Schemas["ReportReviewIn"];

// Phase 3 M7: speculative brainstorms, tracked action plans and explainable connections.
export type Brainstorm = Schemas["Brainstorm"];
export type BrainstormCreate = Schemas["BrainstormCreate"];
export type BrainstormList = Schemas["BrainstormList"];
export type BrainstormBody = Schemas["BrainstormBody"];
export type BrainstormVersion = Schemas["BrainstormVersion"];
export type Plan = Schemas["Plan"];
export type PlanBody = Schemas["PlanBody"];
export type PlanBodyOut = Schemas["PlanBodyOut"];
export type PlanCreate = Schemas["PlanCreate"];
export type PlanList = Schemas["PlanList"];
export type PlanSummary = Schemas["PlanSummary"];
export type PlanVersion = Schemas["PlanVersion"];
export type PlanAction = Schemas["PlanControl"]["action"];
export type PlanState = Plan["state"];
export type StepStatus = Schemas["StepOut"]["status"];
export type PlanStep = Schemas["StepOut"];
export type Availability = Schemas["Availability"];
export type Connection = Schemas["Connection"];
export type ConnectionList = Schemas["ConnectionList"];

// Model-assisted drafts: queued only on request, processed only by the owner's CLI worker, adopted explicitly.
export type Draft = Schemas["Draft"];
export type DraftList = Schemas["DraftList"];
export type DraftRun = Schemas["DraftRun"];
export type DraftKind = Draft["kind"];
export type DraftCreate = Schemas["DraftCreate"];
export type Adopted = Schemas["Adopted"];
export type ResearchDraftBody = Schemas["ResearchDraftBody"];
export type BrainstormDraftBody = Schemas["BrainstormDraftBody"];
export type PlanDraftBody = Schemas["PlanDraftBody"];

// Learn: a real model answers natural questions about one saved post, streamed and saved per post.
export type LearnConversation = Schemas["LearnConversation"];
export type LearnMessage = Schemas["LearnMessage"];
export type LearnContextRef = Schemas["LearnContextRef"];
export type LearnBudget = Schemas["LearnBudget"];
export type LearnSetup = Schemas["LearnSetup"];
export type LearnEvent = Schemas["LearnEvent"];

// Library map (topic-first Home): local organizing, owner corrections, capped Sarvam decisions.
export type LibraryMap = Schemas["LibraryMap"];
export type MapNode = Schemas["MapNode"];
export type YourTopic = Schemas["YourTopic"];
export type OrganizeJob = Schemas["OrganizeJob"];
export type MapStatus = Schemas["MapStatus"];
export type NodePage = Schemas["NodePage"];
export type NodeView = Schemas["NodeView"];
export type NodeCreate = Schemas["NodeCreate"];
export type NodeUpdate = Schemas["NodeUpdate"];
export type ArchiveResult = Schemas["ArchiveResult"];
export type ReviewPage = Schemas["ReviewPage"];
export type ReviewEntry = Schemas["ReviewEntry"];
export type ItemPlacements = Schemas["ItemPlacements"];
export type Placement = Schemas["Placement"];
export type PathEntry = Schemas["PathEntry"];
export type MapSearch = Schemas["MapSearch"];
export type MapSort = "newest" | "oldest" | "best_match" | "a_z" | "z_a";
export type PlacementAction = Schemas["PlacementChange"]["action"];

// GitHub Stars: starred repositories synced read-only from GitHub; Learn answers name exactly what they read.
export type GitHubStatus = Schemas["GitHubStatus"];
export type GitHubRun = Schemas["GitHubRun"];
export type GitHubRepo = Schemas["GitHubRepo"];
export type RepoBrief = Schemas["RepoBrief"];
export type LearnSourceRef = Schemas["LearnSourceRef"];

// Home search (S2): the best matching paragraph inside an item, and matching research evidence and reports.
export type SearchItem = Schemas["SearchItem"];
export type SearchPassage = Schemas["SearchPassage"];
export type SearchResearch = Schemas["SearchResearch"];

// Ask My Library (S5): one question across everything saved, streamed like Learn; connections on item pages.
export type AskHome = Schemas["AskHome"];
export type AskConversation = Schemas["AskConversation"];
export type AskConversationSummary = Schemas["AskConversationSummary"];
export type AskMessage = Schemas["AskMessage"];
export type AskEvent = Schemas["AskEvent"];
export type AskQuestion = Schemas["AskQuestion"];
export type Connections = Schemas["Connections"];
export type ItemConnection = Schemas["ItemConnection"];
export type Relation = NonNullable<ItemConnection["relation"]>;

// Research this (S6): one approval for a bounded investigation.
export type Investigation = Schemas["Investigation"];
export type InvestigationSource = Schemas["InvestigationSource"];
export type InvestigationQuery = Schemas["InvestigationQuery"];
export type InvestigationStart = Schemas["InvestigationStart"];
export type InvestigationReview = Schemas["InvestigationReview"];

// AI spending: the shared allowance and owner-set limits per feature (S3).
export type Spending = Schemas["Spending"];
export type FeatureSpending = Schemas["FeatureSpending"];
export type AiFeature = FeatureSpending["feature"];
export type LimitsUpdate = Schemas["LimitsUpdate"];
