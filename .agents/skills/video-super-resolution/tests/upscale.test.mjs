import { test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawnSync } from 'node:child_process';
import { copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = fileURLToPath(new URL('../../../../', import.meta.url));
const scripts = '.agents/skills/video-super-resolution/scripts';
const missingTools = ['ffmpeg', 'ffprobe'].some(tool => spawnSync(tool, ['-version']).status !== 0);
const native = !missingTools && process.platform === 'darwin' && process.env.RUN_LOCAL_SR === '1';
const folder = 'library/视频/剧情/EP01/EP01-S01';
const silent = folder + '/2 雪景.mp4';
const sound = folder + '/10 脚步.mp4';

function fixture(t) {
  // Isolate the CLI from the developer's .env.local and any production projects.
  const root = mkdtempSync(join(tmpdir(), 'local-sr-'));
  t.after(() => rmSync(root, { recursive: true }));
  mkdirSync(join(root, scripts), { recursive: true });
  mkdirSync(join(root, 'scripts'));
  for (const name of ['upscale.py', 'upscale.mm', 'sr_media.py']) {
    copyFileSync(join(repo, scripts, name), join(root, scripts, name));
  }
  for (const name of ['video-format-gate.py', 'dialogue_gate.py']) {
    copyFileSync(join(repo, 'scripts', name), join(root, 'scripts', name));
  }
  const workspace = join(root, 'temporary-workspace');
  const file = name => join(workspace, 'sample', name);
  mkdirSync(file(folder), { recursive: true });
  writeFileSync(file('project.json'), JSON.stringify({ schemaVersion: 1, name: '合成测试' }));
  const lock = {
    orientation: 'landscape', aspectRatio: '16:9', locked: true,
    timelineWidth: 1920, timelineHeight: 1080, authority: 'test', canvasIds: [],
  };
  writeFileSync(file('PRODUCTION_RULES.md'), ['<!-- VIDEO_FORMAT_LOCK -->', '```json', JSON.stringify(lock), '```'].join('\n'));
  function clip(name, size = '1280x720', ...args) {
    execFileSync('ffmpeg', ['-nostdin', '-v', 'error', '-f', 'lavfi', '-i', `testsrc2=s=${size}:r=24:d=0.5`,
      ...args, '-c:v', 'libx264', '-preset', 'ultrafast', file(name)]);
  }
  clip(silent);
  clip(sound, '1280x720', '-f', 'lavfi', '-i', 'sine=sample_rate=48000:duration=0.5', '-c:a', 'aac');
  function run(...args) {
    return spawnSync('python3', [join(scripts, 'upscale.py'), '--project', 'sample', '--scope', 'EP01', ...args], {
      cwd: root, encoding: 'utf8', env: { ...process.env, MATERIAL_CENTER_WORKSPACE: workspace }, timeout: 90000,
    });
  }
  function success(...args) {
    const result = run(...args);
    assert.equal(result.status, 0, result.error?.message ?? result.stderr);
    return JSON.parse(result.stdout);
  }
  return { file, run, success, clip };
}

test('dry run sorts folders numerically and keeps explicit input order without writing', { skip: missingTools }, t => {
  const { file, success } = fixture(t);
  const plan = (...args) => success('--dry-run', '--input', ...args).items.map(item => item.source);
  assert.deepEqual(plan(silent), [silent]);
  assert.deepEqual(plan(folder), [silent, sound]);
  assert.deepEqual(plan(sound, '--input', silent), [sound, silent]);
  assert.equal(existsSync(file('生产记录')), false);
});

test('preflight rejects path escapes, links, portrait inputs under landscape lock, and VFR', { skip: missingTools }, t => {
  const { file, run, clip, success } = fixture(t);
  success('--dry-run', '--input', sound);
  copyFileSync(file(sound), file('../outside.mp4'));
  symlinkSync(file(sound), file('link.mp4'));
  clip('portrait.mp4', '720x1280');
  clip('gap.mp4', '1280x720', '-vf', 'select=not(eq(n\\,3))', '-fps_mode', 'vfr');
  for (const input of ['../outside.mp4', 'link.mp4', 'portrait.mp4', 'gap.mp4']) {
    const result = run('--dry-run', '--input', input);
    assert.ok(result.status > 0, `Unexpected result for ${input}: ${result.stdout}`);
  }
  assert.equal(existsSync(file('生产记录')), false);
});

test('native batch preserves timing and AAC or silence, writes comparisons and versions repeat runs', { skip: !native }, t => {
  const { file, success } = fixture(t);
  const audioHash = name => execFileSync('ffmpeg', ['-v', 'error', '-i', file(name), '-map', '0:a:0',
    '-c:a', 'copy', '-f', 'hash', '-'], { encoding: 'utf8' });
  const original = readFileSync(file(sound));
  const first = success('--input', folder, '--compare');
  assert.deepEqual(first.items.map(item => item.source), [silent, sound]);
  for (const name of [first.manifest, ...first.items.flatMap(item => [item.output, item.comparison])]) {
    assert.match(name, /^生产记录\/postprod\/EP01\//);
    assert.ok(existsSync(file(name)));
  }
  for (const { source, output, comparison } of first.items) {
    assert.notEqual(output, comparison);
    for (const name of [output, comparison]) {
      const { streams } = JSON.parse(execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-of', 'json', file(name)]));
      const video = streams.find(s => s.codec_type === 'video');
      assert.deepEqual([video.width, video.height, video.avg_frame_rate, video.nb_frames], [2560, 1440, '24/1', '12']);
      assert.deepEqual([video.color_space, video.color_primaries, video.color_transfer], ['bt709', 'bt709', 'bt709']);
      assert.equal(streams.some(s => s.codec_type === 'audio'), source === sound);
      if (source === sound) assert.equal(audioHash(name), audioHash(sound));
    }
  }
  const saved = readFileSync(file(first.items[0].output));
  const again = success('--input', folder, '--compare');
  assert.notEqual(again.manifest, first.manifest);
  assert.notEqual(again.items[0].output, first.items[0].output);
  assert.deepEqual(readFileSync(file(first.items[0].output)), saved);
  assert.deepEqual(readFileSync(file(sound)), original);
});
