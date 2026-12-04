-- 040: 开单基准快照与签单生效的新基准世代。
-- 一条封边可有多处当前离群点，同一基准上允许存在多张 Correction 单；
-- 每张单记录开单时的基准，签单时用复采移量 + 原压痕宽度/暗份额重跑 LOF，
-- 并在同一事务内发布新基准与新离群结果。

-- 同一封边不再限制只能有一张压校单。
ALTER TABLE press_corrections DROP CONSTRAINT IF EXISTS press_corrections_track_ref_key;

-- 基准世代：v1 来自开检，之后每次成功签单发布一个新版本。
CREATE TABLE IF NOT EXISTS fold_baselines (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    track_ref text NOT NULL REFERENCES edge_tracks(ref),
    version integer NOT NULL CHECK (version >= 1),
    origin text NOT NULL CHECK (origin IN ('benchmark', 'sign')),
    correction_ref text REFERENCES press_corrections(ref),
    sample_count smallint NOT NULL CHECK (sample_count >= 8),
    trace_digest char(64) NOT NULL,
    created_by text REFERENCES users(username),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (track_ref, version)
);

-- 每个基准世代逐点冻结的检测输入（移量/原宽度/暗份额）与 LOF 结果。
CREATE TABLE IF NOT EXISTS fold_baseline_points (
    baseline_id bigint NOT NULL REFERENCES fold_baselines(id) ON DELETE CASCADE,
    mark_cm smallint NOT NULL CHECK (mark_cm BETWEEN 1 AND 150),
    shift_mm numeric(5,2) NOT NULL CHECK (shift_mm BETWEEN -12 AND 12),
    crease_width_mm numeric(5,2) NOT NULL CHECK (crease_width_mm BETWEEN 0 AND 12),
    dark_fraction numeric(4,3) NOT NULL CHECK (dark_fraction BETWEEN 0 AND 1),
    negative_factor numeric(10,5) NOT NULL CHECK (negative_factor <= 0),
    flagged boolean NOT NULL,
    PRIMARY KEY (baseline_id, mark_cm)
);
CREATE INDEX IF NOT EXISTS fold_baseline_points_flagged_idx
    ON fold_baseline_points (baseline_id, mark_cm) WHERE flagged;

-- 开单时锁定的基准（“当时的基准”）。
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS opened_baseline_id bigint REFERENCES fold_baselines(id);
-- 当前待签复采对齐的基准：首次等于开单基准；被后签退回后重新复采时对齐当前基准。
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS accept_baseline_id bigint REFERENCES fold_baselines(id);
-- 本单签单成功后原子发布的新基准。
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS signed_baseline_id bigint REFERENCES fold_baselines(id);
-- 最近一次并发签发被退回时所依据的当前基准。
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS last_bounce_baseline_id bigint REFERENCES fold_baselines(id);
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS signed_at timestamptz;
ALTER TABLE press_corrections ADD COLUMN IF NOT EXISTS bounce_count integer NOT NULL DEFAULT 0;

-- “后签退回”增加 returned 阶段：目标在新基准中仍离群时须重新复采。
ALTER TABLE press_corrections DROP CONSTRAINT IF EXISTS press_corrections_phase_check;
ALTER TABLE press_corrections ADD CONSTRAINT press_corrections_phase_check
    CHECK (phase IN ('needs_trace', 'drifted', 'returned', 'reviewable', 'signed'));

-- 当前基准指针与版本号；fold_outliers 始终镜像当前基准的逐点结果。
ALTER TABLE fold_inspections ADD COLUMN IF NOT EXISTS baseline_id bigint REFERENCES fold_baselines(id);
ALTER TABLE fold_inspections ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
