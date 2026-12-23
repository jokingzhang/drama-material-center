import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
const template = readFileSync(new URL('../assets/metal/player.html', import.meta.url), 'utf8');


function element() {
  return {
    style: { setProperty(k, v) { this[k] = v; } }, children: [], classList: new Set(),
    appendChild(child) { this.children.push(child); },
    setAttribute(k, v) { this[k] = v; },
    set innerHTML(value) { throw Error('Unexpected HTML injection'); },
  };
}

function load(overrides = {}) {
  const config = {
    title:'画面 <示例>', width:1440, height:810, fps:30, frames:150,
    shots:[{ start:0, title:'全景' }, { start:39, title:'特写', note:'</script><b>看动作</b>' },
           { start:120, title:'回退' }],
    sources:[{ src:'../视频/配音 01.mp4',label:'带声',download:true },
             { src:'silent.mp4',label:'无声',download:true },
             { src:'../旧版.mp4',label:'对照',download:false }],
    strip:'图集.jpg', ...overrides,
  };
  const html = template.replace('__PREVIS_CONFIG__', () => JSON.stringify(config).replaceAll('<','\\u003c'));
  const ids = Object.fromEntries(Array.from(html.matchAll(/ id="([^"]+)"/g), m => [m[1], element()]));
  ids.config.textContent = html.match(/id="config" type="application\/json">([^<]+)<\/script>/)[1];
  ids.speed.value = '1';
  const events = {}, raf = new Map();
  let id = 0;
  const document = {
    getElementById: key => ids[key], createElement: element, body:element(),
    addEventListener: (type, handler) => { events[type] = handler; },
  };
  const video = Object.assign(ids.film, {
    paused:true, currentTime:0, playbackRate:1,
    load() { this.currentTime = 0; this.playbackRate = 1; },
    play() { this.paused = false; this.onplay(); return Promise.resolve(); },
    pause() { this.paused = true; this.onpause(); },
  });
  vm.runInNewContext(html.match(/<script>([\s\S]+?)<\/script>/)[1], {
    document,
    requestAnimationFrame(fn) { raf.set(++id,fn); return id; },
    cancelAnimationFrame(key) { raf.delete(key); },
  });
  video.onloadedmetadata();
  function tick(f) {
    video.currentTime = f/config.fps;
    const callbacks = Array.from(raf.values());
    raf.clear();
    callbacks.forEach(fn => fn());
  }
  const frame = () => Math.floor(video.currentTime*config.fps);
  return { ...ids, video, frame, tick, body:document.body, cards:ids.chapters.children, events };
}

test('shot buttons, timing, active caption and loop boundaries', () => {
  const p = load();
  assert.equal(p.cards.length,3);
  assert.equal(p.cards[1].children[0].children[0].style.left,'-100%');
  assert.equal(p.cards[2].children[0].children[0].style.width,'300%');
  assert.equal(p.title.textContent,'画面 <示例>');
  assert.deepEqual(p.downloads.children.map(a=>a.href),['../视频/配音 01.mp4','silent.mp4']);
  p.cards[1].onclick();
  assert.equal(p.frame(),39);
  assert.equal(p.video.paused,false);
  assert.equal(p.note.textContent,'</script><b>看动作</b>');
  p.loop.onclick();
  p.tick(119);
  assert.equal(p.frame(),119);
  p.tick(120);
  assert.equal(p.frame(),39);
  assert.equal(p.cards[1]['aria-current'],'true');
  p.cards[2].onclick();
  p.video.pause();
  p.video.onended();
  assert.equal(p.frame(),120);
  assert.equal(p.video.paused,false);
  p.all.onclick();
  assert.equal(p.loop['aria-pressed'],'false');
  assert.equal(p.frame(),0);
  p.tick(39);
  assert.equal(p.cards[1]['aria-current'],'true');
  p.tick(120);
  assert.equal(p.cards[1]['aria-current'],'false');
  assert.equal(p.note.textContent,'回退');
});

test('same-frame switch preserves playback state and speed, including during source loading', () => {
  const p = load();
  p.speed.value = '0.25';
  p.speed.onchange();
  p.all.onclick();
  p.tick(51);
  p.version.value = '1';
  p.version.onchange();
  p.version.value = '2';
  p.version.onchange();
  assert.equal(p.video.src,'../旧版.mp4');
  p.video.onloadedmetadata();
  assert.equal(p.frame(),51);
  assert.equal(p.video.paused,false);
  assert.equal(p.video.playbackRate,0.25);
  p.next.onclick();
  p.version.value = '0';
  p.version.onchange();
  p.next.onclick();
  p.video.onloadedmetadata();
  assert.equal(p.video.src,'../视频/配音 01.mp4');
  assert.equal(p.video.paused,true);
  assert.equal(p.frame(),53);
});

test('single portrait source, one shot, frame stepping and keyboard clamping', () => {
  const p = load({width:720,height:1280,fps:60,frames:3,shots:[{start:0,title:'全程'}],
                  sources:[{src:'./单镜.mp4',label:'当前',download:false}]});
  assert(p.body.classList.has('portrait'));
  assert.equal(p.body.style['--shape'],'720/1280');
  assert.equal(p.cards.length,1);
  assert.equal(p.version.disabled,true);
  assert.equal(p.downloads.children.length,0);
  p.prev.onclick();
  assert.equal(p.frame(),0);
  p.loop.onclick();
  p.next.onclick();
  assert.equal(p.video.paused,true);
  assert.equal(p.loop['aria-pressed'],'false');
  assert.equal(p.frame(),1);
  p.events.keydown({ target:{matches:()=>false},key:'ArrowRight',preventDefault(){} });
  assert.equal(p.frame(),2);
  p.next.onclick();
  assert.equal(p.frame(),2);
  p.prev.onclick();
  assert.equal(p.frame(),1);
});

test('unit files download independently without changing the master clock', () => {
  const p = load({unitDownloads:[{src:'../U01.mp4',label:'U01'},{src:'../U02.mp4',label:'U02'}]});
  assert.equal(p.version.children.length,3);
  assert.deepEqual(p.downloads.children.slice(-2).map(a=>a.href),['../U01.mp4','../U02.mp4']);
  p.cards[2].onclick();
  assert.equal(p.frame(),120);
});

test('action markers seek local frames without adding cuts, also during source switching', () => {
  assert.equal(load().cue.hidden,true);
  const p=load({shots:[{start:0,title:'长镜头'}],cues:[
    {id:'LIFT',frame:100,localFrame:0,note:'抬手'},
    {id:'TURN',frame:127,localFrame:27,note:'转动 <物件>'}
  ]});
  assert.equal(p.cue.hidden,false);
  assert.equal(p.cards.length,1);
  p.loop.onclick();
  p.cue.value=p.cue.children[1].value;
  p.cue.onchange();
  assert.equal(p.frame(),27);
  assert.equal(p.video.paused,true);
  assert.equal(p.loop['aria-pressed'],'false');
  p.version.value='1';
  p.version.onchange();
  p.cue.value=p.cue.children[0].value;
  p.cue.onchange();
  p.video.onloadedmetadata();
  assert.equal(p.frame(),0);
  assert.equal(p.video.paused,true);
});

test('media paths are relative and local', () => {
  for(const src of ['https://example.test/vid.mp4', 'javascript:alert(1)', '//remote/', '/abs.mp4', '\\bad']) {
    assert.throws(() => load({sources:[{src,label:'测试'}]}),/相对路径/);
    assert.throws(() => load({strip:src}),/相对路径/);
    assert.throws(() => load({unitDownloads:[{src,label:'U01'}]}),/相对路径/);
  }
});
