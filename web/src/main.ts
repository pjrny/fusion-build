type Gain = { value: string | null; unit: string };

type DeltaBand = {
  value: string | null;
  calibration_status: string;
  sensitivity_rank: number | null;
  delta: { low: number | null; high: number | null; half_width: number | null; coordinates?: string };
  bounds?: { low: number | null; high: number | null };
  evidence_source: { name?: string; kind?: string; status?: string };
};

type IndexFile = {
  notes: string;
  standing_675mw_q1000: Record<
    string,
    {
      run_id: string;
      config: string;
      q_sci: string;
      q_eng: string;
      q_wall: string;
      q_eng_rounded: number;
      q_wall_rounded: number;
      receipt_sha256: string;
      evidence_label: string;
    }
  >;
  q_sci_ledger: Array<{
    run_id: string;
    q_sci: string;
    q_eng: string;
    q_wall: string;
    alpha_heating_fraction: string;
    receipt_sha256: string;
  }>;
  families: Array<{
    slug: string;
    name: string;
    maturity: string;
    status: string;
    notes: string;
    enabled: boolean;
  }>;
  runs: string[];
};

type RunResult = {
  run_id: string;
  family: string;
  status: string;
  q_sci: Gain;
  q_eng: Gain;
  q_wall: Gain;
  evidence_label: string;
  receipt_sha256: string;
  created_at: string;
  calibration_status?: string;
  discrepancy?: {
    calibration_status: string;
    gains: Record<string, DeltaBand>;
  };
};

function show(value: string | null | undefined): string {
  if (value === null || value === undefined) {
    return '<span class="unknown">UNKNOWN (unmodeled)</span>';
  }
  return value;
}

function showBand(band: DeltaBand | undefined): string {
  if (!band) {
    return '<span class="unknown">UNKNOWN (unmodeled)</span>';
  }
  const half = band.delta?.half_width;
  const status = band.calibration_status || "UNVALIDATED";
  if (band.value === null || band.value === undefined) {
    return `<span class="unknown">UNKNOWN (unmodeled)</span><div class="muted">${status}</div>`;
  }
  if (half === null || half === undefined) {
    return `<div class="muted">${status}</div>`;
  }
  const low = band.delta.low;
  const high = band.delta.high;
  const boundLow = band.bounds?.low ?? null;
  const boundHigh = band.bounds?.high ?? null;
  const fmt = (n: number | null) => (n === null || n === undefined ? "?" : Number(n).toFixed(4));
  return `<div class="delta">residual delta [${fmt(low)}, ${fmt(high)}]</div><div class="delta">absolute bounds [${fmt(boundLow)}, ${fmt(boundHigh)}]</div><div class="muted">${status}</div>`;
}

function baseUrl(): string {
  return import.meta.env.BASE_URL;
}

async function loadJson<T>(path: string): Promise<T> {
  const response = await fetch(`${baseUrl()}${path}`);
  if (!response.ok) {
    throw new Error(`Failed to load ${path}: ${response.status}`);
  }
  return (await response.json()) as T;
}

function render(index: IndexFile, runs: RunResult[]): void {
  const app = document.querySelector("#app");
  if (!app) return;

  const runById = new Map(runs.map((run) => [run.run_id, run]));

  const standingRows = Object.values(index.standing_675mw_q1000)
    .map((row) => {
      const run = runById.get(row.run_id);
      const gains = run?.discrepancy?.gains;
      return `<tr>
        <td>${row.config}</td>
        <td>${row.q_sci}${gains ? `<div class="delta">${showBand(gains.q_sci)}</div>` : ""}</td>
        <td>${row.q_eng_rounded.toFixed(4)}<div class="muted"><code>${row.q_eng}</code></div>${
          gains ? `<div class="delta">${showBand(gains.q_eng)}</div>` : ""
        }</td>
        <td>${row.q_wall_rounded.toFixed(4)}<div class="muted"><code>${row.q_wall}</code></div>${
          gains ? `<div class="delta">${showBand(gains.q_wall)}</div>` : ""
        }</td>
        <td>${row.evidence_label}<div class="muted">${run?.calibration_status ?? "UNVALIDATED"}</div></td>
      </tr>`;
    })
    .join("");

  const familyRows = index.families
    .map(
      (fam) => `<tr>
        <td>${fam.name}</td>
        <td>${fam.maturity}</td>
        <td>${fam.status}</td>
        <td>${fam.notes}</td>
      </tr>`
    )
    .join("");

  const ledgerRows = index.q_sci_ledger
    .map((row) => {
      const run = runById.get(row.run_id);
      const gains = run?.discrepancy?.gains;
      return `<tr>
        <td>${row.q_sci}</td>
        <td><code>${row.alpha_heating_fraction}</code></td>
        <td><code>${row.q_eng}</code></td>
        <td><code>${row.q_wall}</code></td>
        <td>${gains ? showBand(gains.q_sci) : "—"}</td>
        <td>${gains ? showBand(gains.q_eng) : "—"}</td>
        <td>${gains ? showBand(gains.q_wall) : "—"}</td>
        <td><code>${row.receipt_sha256.slice(0, 12)}…</code></td>
      </tr>`;
    })
    .join("");

  const receiptRows = runs
    .map((run) => {
      const gains = run.discrepancy?.gains;
      return `<tr>
        <td><code>${run.run_id}</code></td>
        <td>${run.status}</td>
        <td>${show(run.q_sci.value)}<div class="delta">${showBand(gains?.q_sci)}</div></td>
        <td>${show(run.q_eng.value)}<div class="delta">${showBand(gains?.q_eng)}</div></td>
        <td>${show(run.q_wall.value)}<div class="delta">${showBand(gains?.q_wall)}</div></td>
        <td>${run.evidence_label}</td>
        <td>${run.calibration_status ?? run.discrepancy?.calibration_status ?? "UNVALIDATED"}</td>
        <td><code>${run.receipt_sha256}</code></td>
      </tr>`;
    })
    .join("");

  const demo = index.standing_675mw_q1000.eu_demo_fixed;
  const demoRun = runById.get(demo.run_id);
  const demoGains = demoRun?.discrepancy?.gains;

  app.innerHTML = `
    <main>
      <h1>Fusion Build Workbench</h1>
      <p class="lede">
        Plain-language view of the siloed Tier-0 fusion ledger. One pixel is a typed
        reactor operating point. This page reads committed JSON from the repository.
        It does not run solvers and it does not invent missing numbers.
      </p>
      <div class="banner">
        Nothing here is a validated reactor design. Q_sci, Q_eng, and Q_wall are
        different gains and are shown separately, each with its own delta band and
        calibration status. AI is never counted as energy gain.
        Unmodeled values stay UNKNOWN. Real calibrations remain TODO against named
        sources such as the Fusion Equilibrium Challenge (9,121 DIII-D and MAST shots).
      </div>

      <section>
        <h2>What the standing point says</h2>
        <p>
          At 675 MW fusion power and scientific gain Q_sci = 1000, the plasma is
          0.5% short of ignition. Plant recirculation still dominates: net-electric
          Q_eng for the EU-DEMO-like fixed-load ledger is
          <strong>${demo.q_eng_rounded.toFixed(4)}</strong>, and whole-plant
          Q_wall is <strong>${demo.q_wall_rounded.toFixed(4)}</strong>.
          Point values stay exact. Delta bands are uncalibrated priors until named
          sources are ingested.
        </p>
        <div class="gains">
          <div class="gain">
            <h3>Q_sci = P_fus / P_heat</h3>
            <div class="value">${demo.q_sci}</div>
            <div class="delta">${showBand(demoGains?.q_sci)}</div>
          </div>
          <div class="gain">
            <h3>Q_eng (net electric)</h3>
            <div class="value">${demo.q_eng_rounded.toFixed(4)}</div>
            <div class="delta">${showBand(demoGains?.q_eng)}</div>
          </div>
          <div class="gain">
            <h3>Q_wall (whole plant)</h3>
            <div class="value">${demo.q_wall_rounded.toFixed(4)}</div>
            <div class="delta">${showBand(demoGains?.q_wall)}</div>
          </div>
        </div>
      </section>

      <section>
        <h2>675 MW, Q_sci = 1000 plant configs</h2>
        <table>
          <thead><tr><th>Config</th><th>Q_sci + delta</th><th>Q_eng + delta</th><th>Q_wall + delta</th><th>Evidence / calibration</th></tr></thead>
          <tbody>${standingRows}</tbody>
        </table>
      </section>

      <section>
        <h2>Q_sci ledger (EU-DEMO-like fixed loads)</h2>
        <table>
          <thead><tr><th>Q_sci</th><th>Alpha heating fraction</th><th>Q_eng</th><th>Q_wall</th><th>Q_sci delta</th><th>Q_eng delta</th><th>Q_wall delta</th><th>Receipt</th></tr></thead>
          <tbody>${ledgerRows}</tbody>
        </table>
      </section>

      <section>
        <h2>Family maturity</h2>
        <table>
          <thead><tr><th>Family</th><th>Maturity</th><th>Status</th><th>Notes</th></tr></thead>
          <tbody>${familyRows}</tbody>
        </table>
      </section>

      <section>
        <h2>Run receipts</h2>
        <table>
          <thead><tr><th>Run</th><th>Status</th><th>Q_sci</th><th>Q_eng</th><th>Q_wall</th><th>Evidence</th><th>Calibration</th><th>SHA-256</th></tr></thead>
          <tbody>${receiptRows}</tbody>
        </table>
      </section>
    </main>
  `;
}

async function boot(): Promise<void> {
  const app = document.querySelector("#app");
  try {
    const index = await loadJson<IndexFile>("data/index.json");
    const runs = await Promise.all(
      index.runs.map((runId) => loadJson<RunResult>(`data/${runId}.json`))
    );
    render(index, runs);
  } catch (err) {
    if (app) {
      app.innerHTML = `<main><h1>Fusion Build Workbench</h1><p>${String(err)}</p></main>`;
    }
  }
}

void boot();
