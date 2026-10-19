// Chooses the ApiClient. Production builds can never select mock mode: the development branch,
// its dynamic import and the synthetic-620 dataset are removed from production bundles.
import type { MockDataset } from "@/mocks/mock-client";
import type { ApiClient } from "./client";
import { HttpApiClient } from "./http-client";

export async function createApiClient(): Promise<ApiClient> {
  if (process.env.NODE_ENV === "development") {
    const [{ MockApiClient }, { isScenario }, dataset] = await Promise.all([
      import("@/mocks/mock-client"),
      import("@/mocks/scenarios"),
      import("@/mocks/synthetic620.gen.json"),
    ]);
    const requested = new URLSearchParams(window.location.search).get("scenario");
    // Contract conformance of every dataset entry is proven by tests/test_synthetic620.py (Pydantic models).
    return new MockApiClient(dataset.default as unknown as MockDataset, isScenario(requested) ? requested : "default");
  }
  return new HttpApiClient();
}
