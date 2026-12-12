#!/usr/bin/env node

import { appendFileSync } from "node:fs";
import { visibilityBudget } from "../src/visibility-budget.js";
import { fileURLToPath } from "node:url";
import {
  CleanupPendingError,
  MAX_DELETE_BATCH_SIZE,
  retireObsoleteGenerations,
} from "../src/retention.js";
import {
  ACTIVE_PROFILE,
  getVectorsByIds,
  VectorVisibilityPendingError,
  cloudflareJson,
  d1Query,
  ensureReadinessTable,
  isRetryableCloudflareError,
  listAllVectorIds,
  readinessFor,
  requireConfiguration,
} from "./seed.js";
import { readinessQueries } from "../src/vector-readiness.js";

const ACCOUNT_ID = process.env.CLOUDFLARE_ACCOUNT_ID;
const INDEX_NAME = ACTIVE_PROFILE.index;
const VERIFY_TIMEOUT_MS = Number.parseInt(process.env.VECTOR_VERIFY_TIMEOUT_MS || "600000", 10);
const VERIFY_MAX_TIMEOUT_MS = Number.parseInt(process.env.VECTOR_VERIFY_MAX_TIMEOUT_MS || "1200000", 10);
const VERIFY_INTERVAL_MS = Number.parseInt(process.env.VECTOR_VERIFY_INTERVAL_MS || "5000", 10);
const API_BASE = `https://api.cloudflare.com/client/v4/accounts/${ACCOUNT_ID}`;

function retainedGenerations() {
  const values = (process.env.RETAIN_GENERATIONS || "")
    .split(",")
    .map((value) => value.trim())
    .filter(Boolean);
  if (!values.length || values.length > 2) {
    throw new Error(
      "RETAIN_GENERATIONS must contain catalog-current and, when available, catalog-previous (comma separated)"
    );
  }
  return [...new Set(values)];
}

async function assertRetainedReady(generations) {
  for (const generationId of generations) {
    const readiness = await readinessFor(generationId);
    if (readiness?.status !== "ready") {
      throw new Error(`Refusing to prune: retained generation ${generationId} is not ready`);
    }
  }
}

async function markStatus(state) {
  const { sql, params } = readinessQueries(ACTIVE_PROFILE).retire(state);
  await d1Query(sql, params);
}

async function deleteBatch(ids) {
  if (!ids.length || ids.length > MAX_DELETE_BATCH_SIZE) {
    throw new Error(
      `Vectorize delete accepts between 1 and ${MAX_DELETE_BATCH_SIZE} IDs; received ${ids.length}`
    );
  }
  const result = await cloudflareJson(
    `${API_BASE}/vectorize/v2/indexes/${INDEX_NAME}/delete_by_ids`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ids }),
    }
  );
  const mutationId = result.mutationId || result.mutation_id;
  if (!mutationId) throw new Error("Vectorize delete returned no mutation ID");
  return mutationId;
}

export async function waitUntilAbsent(ids, {
  getVectors = getVectorsByIds, now = Date.now,
  sleep = ms => new Promise(resolve => setTimeout(resolve, ms)),
  idleMs = VERIFY_TIMEOUT_MS, maxMs = VERIFY_MAX_TIMEOUT_MS,
  log = console.log,
} = {}) {
  const budget = visibilityBudget({idleMs, maxMs, now});
  const pending = new Set(ids);
  budget.progress(pending.size);
  let lastError = null;
  while (now() < budget.deadline) {
    try {
      await getVectors([...pending], {deadline: budget.deadline, onBatch(requested, vectors) {
        const found = new Set(vectors.map(v => v.id));
        if (vectors.some(v => !requested.includes(v.id))) throw new Error('Unexpected vector during cleanup verification');
        for (const id of requested) if (!found.has(id)) pending.delete(id);
        budget.progress(pending.size);
      }});
      lastError = null;
    } catch (error) {
      if (!(error instanceof VectorVisibilityPendingError) && !isRetryableCloudflareError(error)) throw error;
      lastError = error;
    }
    log(JSON.stringify({phase:'vector-cleanup',requested:ids.length,remaining:pending.size,elapsedMs:budget.elapsedMs,error:lastError?.message}));
    if (!pending.size) return;
    await sleep(Math.max(0, Math.min(VERIFY_INTERVAL_MS, budget.deadline - now())));
  }
  throw new CleanupPendingError(`Vector cleanup timed out: remaining=${pending.size} requested=${ids.length}${lastError ? ': '+lastError.message : ''}`);
}

export async function main() {
  if (process.env.EMBEDDINGS_PAUSED === "true") {
    console.log("Embeddings paused: no vector generation, verification, or deletion performed.");
    return;
  }
  requireConfiguration();
  const retained = retainedGenerations();
  await ensureReadinessTable();
  await assertRetainedReady(retained);
  const query = readinessQueries(ACTIVE_PROFILE).retiring();
  const result = await d1Query(query.sql, query.params);
  const pendingGenerations = Array.isArray(result) ? result[0]?.results || [] : result?.results || [];
  const vectorIds = await listAllVectorIds();
  let pending = 0;
  const retired = await retireObsoleteGenerations({
    vectorIds,
    retainedGenerations: retained,
    pendingGenerations,
    onPending: async ({ generationId, repeated, message }) => {
      pending += 1;
      const text = `${repeated ? "Persistent cleanup backlog" : "Cleanup pending"}: ${generationId}: ${message}. Will retry on the next publication run.`;
      console.warn(`${process.env.GITHUB_ACTIONS ? (repeated ? "::error::" : "::warning::") : ""}${text.replace(/[\r\n]/g, " ")}`);
      if (process.env.GITHUB_STEP_SUMMARY) appendFileSync(process.env.GITHUB_STEP_SUMMARY, `- ${text}\n`);
    },
    markStatus,
    deleteBatch,
    waitUntilAbsent,
  });
  if (process.env.GITHUB_OUTPUT) appendFileSync(process.env.GITHUB_OUTPUT, `cleanup_status=${pending ? "pending" : "complete"}\n`);
  console.log(`Cleanup: ${retired.length} retired, ${pending} pending; retained ${retained.join(", ")}`);
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().catch((error) => {
    console.error(error.stack || error.message);
    process.exitCode = 1;
  });
}
