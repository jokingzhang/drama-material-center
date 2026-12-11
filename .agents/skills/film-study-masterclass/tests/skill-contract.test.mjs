import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync, mkdtempSync, rmSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { join, dirname } from "node:path";
import { tmpdir } from "node:os";
import { fileURLToPath } from "node:url";

const skillRoot = dirname(dirname(fileURLToPath(import.meta.url)));
const repoRoot = dirname(dirname(dirname(skillRoot)));
const jyPython = join(repoRoot, "ops-workspace/.jy-venv/bin/python3");
const pythonBin = existsSync(jyPython) ? jyPython : "python3";

test("film-study-masterclass skill files, scripts, and core v2 SOP clauses are complete", () => {
  const required = [
    "SKILL.md",
    "references/script-schema.md",
    "scripts/ingest_libtv_canvas.py",
    "scripts/align_segment.py",
    "scripts/generate_mentor_tts.py",
    "scripts/render_study_video.py",
    "scripts/qa_segment.py",
    "scripts/concat_episode.py",
  ];
  for (const rel of required) {
    assert.ok(existsSync(join(skillRoot, rel)), `Missing required skill file: ${rel}`);
  }
  const skillMd = readFileSync(join(skillRoot, "SKILL.md"), "utf8");
  for (const phrase of ["公开信息声明", "兜导AIGC", "qa_segment.py", "SHA-256", "主观听感"]) {
    assert.ok(skillMd.includes(phrase), `SKILL.md missing required clause: ${phrase}`);
  }
});

test("render_study_video.py --validate-only enforces node IDs, emojis, dangling keys, pureWatch, and brandBadge", () => {
  const tmp = mkdtempSync(join(tmpdir(), "film-study-validate-"));
  try {
    const dummy = join(tmp, "dummy.png");
    writeFileSync(dummy, "stub");
    const renderPy = join(skillRoot, "scripts/render_study_video.py");

    const badScript = join(tmp, "bad.json");
    writeFileSync(
      badScript,
      JSON.stringify({
        episodeCode: "EP99-S01",
        brandBadge: { text: "" },
        assets: { ok: dummy, missing: join(tmp, "nope.png") },
        segments: [
          {
            id: "ACT0",
            layout: "title_overview",
            chapterLabel: "Test",
            headline: "Test",
            subheadline: "Sub",
            cues: [{ narration: "请看节点 v-XAipmzKPXd 的穿帮画面🔥" }],
          },
          {
            id: "ACT1",
            layout: "cinema_watch",
            chapterLabel: "Watch",
            videoKey: "undeclared_video",
            cues: [{ narration: "", pureWatchDuration: 5.0, videoStart: 0.0 }],
          },
        ],
      }),
    );

    const badRes = spawnSync(pythonBin, [renderPy, "--script", badScript, "--validate-only"], {
      encoding: "utf8",
    });
    assert.notEqual(badRes.status, 0);
    assert.match(badRes.stderr, /brandBadge\.text/);
    assert.match(badRes.stderr, /v-XAipmzKPXd/);
    assert.match(badRes.stderr, /non-BMP emoji/);
    assert.match(badRes.stderr, /missing/i);
    assert.match(badRes.stderr, /undeclared_video/);
    assert.match(badRes.stderr, /hideSubtitles: true/);

    const goodScript = join(tmp, "good.json");
    writeFileSync(
      goodScript,
      JSON.stringify({
        episodeCode: "EP99-S01",
        brandBadge: { text: "兜导AIGC" },
        assets: { ok: dummy },
        segments: [
          {
            id: "ACT0",
            layout: "title_overview",
            chapterLabel: "Test",
            headline: "Test",
            subheadline: "Sub",
            bgAssetKey: "ok",
            cues: [{ narration: "本拉片基于原作者公开分享的成片与公开画布制作。" }],
          },
          {
            id: "ACT1",
            layout: "cinema_watch",
            chapterLabel: "Watch",
            videoKey: "ok",
            cues: [{ narration: "", pureWatchDuration: 5.0, videoStart: 0.0, hideSubtitles: true }],
          },
        ],
      }),
    );

    const goodRes = spawnSync(pythonBin, [renderPy, "--script", goodScript, "--validate-only"], {
      encoding: "utf8",
    });
    assert.equal(goodRes.status, 0, goodRes.stdout + goodRes.stderr);
    assert.match(goodRes.stdout, /VALIDATE PASS/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("align_segment.py exposes multi-group/auto-crop flags and detects duplicate SHA-256 node files", () => {
  const alignPy = join(skillRoot, "scripts/align_segment.py");
  const helpRes = spawnSync(pythonBin, [alignPy, "--help"], { encoding: "utf8" });
  assert.equal(helpRes.status, 0, helpRes.stderr);
  for (const flag of ["--groups", "--all-groups", "--crop-filter", "--audio-check"]) {
    assert.ok(helpRes.stdout.includes(flag), `align_segment.py missing CLI flag ${flag}`);
  }

  const tmp = mkdtempSync(join(tmpdir(), "film-study-dup-"));
  try {
    const f1 = join(tmp, "v-aaa1111111.mp4");
    const f2 = join(tmp, "v-bbb2222222.mp4");
    const f3 = join(tmp, "v-ccc3333333.mp4");
    writeFileSync(f1, "identical-video-bytes");
    writeFileSync(f2, "identical-video-bytes");
    writeFileSync(f3, "distinct-video-bytes");

    const pyCheck = `
import sys, json
from pathlib import Path
sys.path.insert(0, ${JSON.stringify(join(skillRoot, "scripts"))})
import align_segment as a
res = a.find_duplicate_hashes({
  "v-aaa1111111": Path(${JSON.stringify(f1)}),
  "v-bbb2222222": Path(${JSON.stringify(f2)}),
  "v-ccc3333333": Path(${JSON.stringify(f3)}),
})
print(json.dumps(list(res.values())))
`;
    const r = spawnSync(pythonBin, ["-c", pyCheck], { encoding: "utf8" });
    assert.equal(r.status, 0, r.stderr);
    const groups = JSON.parse(r.stdout.trim());
    assert.deepEqual(groups, [["v-aaa1111111", "v-bbb2222222"]]);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("qa_segment.py and concat_episode.py verify stream specs, QA sheet generation, and lossless frame parity", () => {
  const tmp = mkdtempSync(join(tmpdir(), "film-study-e2e-"));
  try {
    const clip1 = join(tmp, "S01.mp4");
    const clip2 = join(tmp, "S02.mp4");
    for (const [out, color] of [[clip1, "0x101828"], [clip2, "0x1b2a41"]]) {
      const mk = spawnSync(
        "ffmpeg",
        [
          "-y", "-v", "error",
          "-f", "lavfi", "-i", `color=c=${color}:s=1920x1080:r=30:d=1`,
          "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
          "-af", "volume=-12dB",
          "-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p",
          "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k",
          "-shortest", out,
        ],
        { encoding: "utf8" },
      );
      assert.equal(mk.status, 0, mk.stderr);
    }

    // Test concat_episode.py lossless frame parity (30 + 30 = 60 frames)
    const merged = join(tmp, "FINAL.mp4");
    const chapMd = join(tmp, "chapters.md");
    const concatPy = join(skillRoot, "scripts/concat_episode.py");
    const cRes = spawnSync(
      pythonBin,
      [concatPy, "--inputs", clip1, clip2, "--out-mp4", merged, "--chapters-md", chapMd],
      { encoding: "utf8" },
    );
    assert.equal(cRes.status, 0, cRes.stdout + cRes.stderr);
    assert.match(cRes.stdout, /60 frames/);
    assert.ok(existsSync(merged));
    assert.match(readFileSync(chapMd, "utf8"), /00:00:01\.000/);

    // Test qa_segment.py on clip1
    const scriptJson = join(tmp, "S01.json");
    const manJson = join(tmp, "manifest.json");
    writeFileSync(
      scriptJson,
      JSON.stringify({
        episodeCode: "EP99-S01",
        fps: 30,
        assets: { v: clip1 },
        segments: [
          {
            id: "ACT1",
            layout: "cinema_watch",
            chapterLabel: "Watch",
            videoKey: "v",
            cues: [{ narration: "", pureWatchDuration: 1.0, videoStart: 0.0, hideSubtitles: true }],
          },
        ],
      }),
    );
    writeFileSync(manJson, JSON.stringify({ lines: {} }));

    const qaDir = join(tmp, "qa");
    const qaPy = join(skillRoot, "scripts/qa_segment.py");
    const qRes = spawnSync(
      pythonBin,
      [qaPy, "--mp4", clip1, "--script", scriptJson, "--manifest", manJson, "--scene-tag", "S01", "--out-dir", qaDir],
      { encoding: "utf8" },
    );
    assert.equal(qRes.status, 0, qRes.stdout + qRes.stderr);
    assert.match(qRes.stdout, /\[QA PASS\]/);
    assert.ok(existsSync(join(qaDir, "S01_qa_sheet.jpg")));
    assert.ok(existsSync(join(qaDir, "S01_qa.json")));
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});

test("render_study_video.py --validate-only rejects skipped asset_board cards and split_prompt blocks (v4)", () => {
  const tmp = mkdtempSync(join(tmpdir(), "film-study-noskip-"));
  try {
    const dummy = join(tmp, "dummy.png");
    writeFileSync(dummy, "stub");
    const renderPy = join(skillRoot, "scripts/render_study_video.py");
    const bad = join(tmp, "skip.json");
    writeFileSync(
      bad,
      JSON.stringify({
        episodeCode: "EP99-S01",
        brandBadge: { text: "兜导AIGC" },
        assets: { ok: dummy },
        segments: [
          {
            id: "ACT2",
            layout: "asset_board",
            chapterLabel: "Assets",
            videoKey: "ok",
            cards: [
              { id: "c1", assetKey: "ok", title: "C1", role: "R1", detail: "D1" },
              { id: "c2", assetKey: "ok", title: "C2", role: "R2", detail: "D2" },
            ],
            cues: [{ narration: "只讲了第一张卡", focusCard: "c1" }],
          },
          {
            id: "ACT3",
            layout: "split_prompt",
            chapterLabel: "Prompt",
            videoKey: "ok",
            promptBlocks: [
              { id: "b1", tag: "B1", text: "T1" },
              { id: "b2", tag: "B2", text: "T2" },
            ],
            cues: [{ narration: "只讲了第一块", highlightBlock: "b1" }],
          },
        ],
      }),
    );
    const res = spawnSync(pythonBin, [renderPy, "--script", bad, "--validate-only"], { encoding: "utf8" });
    assert.notEqual(res.status, 0);
    assert.match(res.stderr, /un-narrated cards.*c2/);
    assert.match(res.stderr, /un-narrated promptBlocks.*b2/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
});
