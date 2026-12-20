// 形式の回帰テスト。案件の判定ロジックや公開処理は呼び出さない。
const assert = require("node:assert/strict");
const { readFileSync, readdirSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const Ajv = require("ajv/dist/2020");

const root = join(__dirname, "..");
const read = path => JSON.parse(readFileSync(join(root, path), "utf8"));
const schemas = readdirSync(join(root, "schemas"))
  .filter(file => file.endsWith(".schema.json"))
  .map(file => read("schemas/" + file));
const ajv = new Ajv({ strict: true, allErrors: true, schemas });
const check = Object.fromEntries(schemas.map(schema => [
  schema.$id.split("/").pop().split(".")[0], ajv.getSchema(schema.$id)
]));

const example = read("examples/process.json");
const project = read("examples/project.json");
const state = read("examples/state.json");
const task = example.tasks.find(t => t.id === "R05");
const proof = example.dependencies.find(d => d.requiredState === "verified");
const release = {
  from: "L03", to: "L04", timing: "start", applicability: "required",
  scope: "release", versionPolicy: "same-build",
  requiredState: "confirmed", requiredOutcome: "approved",
  reason: "承認を受けた版だけを提供する。"
};

function accepts(type, value) {
  const validate = check[type];
  assert.ok(validate(value), ajv.errorsText(validate.errors));
}

function rejects(type, value) {
  assert.equal(check[type](value), false, JSON.stringify(value));
}

test("本定義の5配列とVERSIONを結合して共通スキーマで検査できる", () => {
  const processData = { version: readFileSync(join(root, "VERSION"), "utf8").trim() };
  for (const key of ["phases", "deliverables", "tasks", "dependencies", "gates"]) {
    processData[key] = read(key + ".json");
  }
  accepts("process", processData);
});

test("共通定義と案件の例を別々に読み込める", () => {
  accepts("process", example);
  accepts("project", project);
  assert.equal(project.processVersion, example.version);
  rejects("process", { ...example, project: "private" });
  rejects("project", { ...project, processVersion: "latest" });
});

test("空欄・IDの取り違え・重複・進捗の混入を拒否する", () => {
  rejects("task", { ...task, name: "　 " });
  rejects("task", { ...task, id: "G02" });
  rejects("task", { ...task, completionCriteria: [] });
  rejects("task", { ...task, deliverables: ["DOC-02", "DOC-02"] });
  rejects("task", { ...task, status: "Done" });
  rejects("phase", { ...example.phases[0], gate: "R05" });
  rejects("deliverable", { ...example.deliverables[0], qualityCriteria: [] });
  rejects("gate", { ...example.gates[0], approvalRequired: "yes" });
});

test("条件付きと事象発生時には条件が必要。工程横断は工程を指定しない", () => {
  for (const applicability of ["conditional", "on-event"]) {
    rejects("task", { ...task, applicability });
    accepts("task", { ...task, applicability, when: "対象に変更があった場合" });
  }
  rejects("task", { ...task, when: "常時" });
  rejects("task", { ...task, phase: null });
  rejects("task", { ...task, id: "M02" });
  accepts("task", { ...task, id: "M02", phase: null, applicability: "on-event", when: "変更時" });
});

test("草案は着手に利用でき、参考情報は確定を制限しない", () => {
  const draft = example.dependencies.find(d => d.requiredState === "draft");
  accepts("dependency", draft);
  rejects("dependency", { ...draft, timing: "finalize" });
  rejects("dependency", { ...draft, requiredOutcome: "approved" });
  const { requiredState, ...edge } = draft;
  rejects("dependency", edge);
  accepts("dependency", { ...edge, timing: "reference" });
  rejects("dependency", { ...draft, timing: "reference" });
});

test("検証を要求する依存には、適用条件と根拠の条件を明記する", () => {
  const { requiredOutcome, when, ...edge } = proof;
  accepts("dependency", proof);
  rejects("dependency", { ...edge, when });
  rejects("dependency", { ...edge, requiredOutcome });
  rejects("dependency", { ...proof, requiredOutcome: "approved" });
  rejects("dependency", { ...proof, requiredState: "confirmed" });
});

test("リリース対象の版を照合する指定が必要", () => {
  const { versionPolicy, ...withoutVersion } = release;
  accepts("dependency", release);
  rejects("dependency", withoutVersion);
  rejects("dependency", { ...release, versionPolicy: "reviewed-revision" });
  rejects("dependency", { ...release, scope: "project" });
});

test("案件側の未判定と対象外を区別し、判断には理由を求める", () => {
  const withState = (state, extra = {}) => ({
    ...project, applicability: { R09: { state, ...extra } }
  });
  accepts("project", withState("undecided"));
  for (const state of ["applicable", "not-applicable"]) {
    rejects("project", withState(state));
    rejects("project", withState(state, { reason: " " }));
    accepts("project", withState(state, { reason: "調査範囲の確定に伴う判断" }));
  }
  rejects("project", { ...project, documents: { R09: "docs/" } });
});

test("案件の記録は共通定義・案件設定と分け、状態と検証結果の形式を確認する", () => {
  accepts("state", state);
  rejects("state", project);
  rejects("project", state);
  rejects("state", { ...state, nodes: { R05: { state: "Done" } } });
  rejects("state", { ...state, dependencies: { "R09:R05:finalize": { applicability: "not-applicable" } } });
  const { environment, ...incomplete } = state.evidence[0];
  rejects("state", { ...state, evidence: [incomplete] });
  rejects("state", { ...state, evidence: [{ ...incomplete, environment, result: "approved" }] });
});
