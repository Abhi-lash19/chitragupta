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
