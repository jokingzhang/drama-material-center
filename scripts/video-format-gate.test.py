"""Regression tests for pre-spend project format gates. No network or generation."""
import contextlib
import hashlib
import importlib.util
import io
import json
import pathlib
import sys
import tempfile
import unittest
import wave
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'gate', pathlib.Path(__file__).with_name('video-format-gate.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.lock = {
            'locked': True, 'orientation': 'portrait', 'aspectRatio': '9:16',
            'timelineWidth': 1080, 'timelineHeight': 1920,
            'canvasIds': ['drama-canvas'], 'authority': 'explicit user decision',
        }
        self.write_lock()
        # Format cases isolate this gate; integration cases below re-enable the
        # real dialogue gate to prove a missing dialogue lock cannot spend.
        self.dialogue_patch = patch.object(gate, 'validate_dialogue', return_value={})
        self.dialogue_check = self.dialogue_patch.start()
        self.addCleanup(self.dialogue_patch.stop)

    def write_lock(self, suffix=''):
        (self.root / 'PRODUCTION_RULES.md').write_text(
            '<!-- VIDEO_FORMAT_LOCK -->\n```json\n' + json.dumps(self.lock) + '\n```' + suffix,
            encoding='utf-8')

    def task(self, body=None, **overrides):
        if body is None:
            body = f"画幅：{self.lock['aspectRatio']}\n{{{{Node person}}}}"
        (self.root / 'prompt.md').write_text(body, encoding='utf-8')
        task = {
            'projectUuid': 'drama-canvas', 'promptPath': 'prompt.md',
            'promptSha256': hashlib.sha256(body.encode()).hexdigest(),
            'mediaNodeIds': ['person'], 'localPublicationVerified': True,
            'mediaTypes': {'person': 'image'},
            'textNodeId': 'text', 'model': 'Wan 3.0', 'resolution': '720P',
            'durationSeconds': 8, 'x': 100, 'y': 200, 'name': 'scene',
        }
        task.update(overrides)
        return task

    def audio_task(self, seconds=(8, 7), **overrides):
        ids = [f'audio-{i}' for i in range(len(seconds))]
        refs = {}
        for node, duration in zip(ids, seconds):
            path = self.root / (node + '.wav')
            with wave.open(str(path), 'wb') as stream:
                stream.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                stream.writeframes(b'\x00\x00' * round(duration * 8000))
            refs[node] = {'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        body = '画幅：9:16\n' + '\n'.join('{{Node ' + node + '}}' for node in ['person', *ids])
        return self.task(body, mediaNodeIds=['person', *ids],
                         mediaTypes={'person': 'image', **{node: 'audio' for node in ids}},
                         audioReferences=refs, **overrides)

    def test_repeated_bound_assets_in_shots_create_only_one_input_per_asset(self):
        body = ('画幅：9:16\n人物：{{Node person}}\n入口：{{Node door}}\n对街：{{Node street}}\n'
                '镜头1以{{Node door}}为背景。\n镜头2以{{Node street}}为背景，拍{{Node person}}。')
        task = self.task(body, mediaNodeIds=['person', 'door', 'street'],
                         mediaTypes={node: 'image' for node in ['person', 'door', 'street']})

        def response(args):
            if 'create' in args:
                return {'nodeKey': 'created'}
            return {'nodeKey': args[1], 'data': {'type': 'image'}}

        with patch.object(gate, 'cli', side_effect=response) as remote:
            self.invoke('create', task)
        command = next(call.args[0] for call in remote.call_args_list if 'create' in call.args[0])
        inputs = [command[i + 1] for i, value in enumerate(command) if value == '--left']
        self.assertEqual(inputs, ['person', 'door', 'street'])
        self.assertEqual(command[command.index('--prompt') + 1], body)
        self.assertIs(json.loads((self.root / 'task.json').read_text())['connectTextNode'], False)

    def test_repeated_mentions_do_not_allow_unknown_missing_or_reordered_inputs(self):
        for body in [
            '画幅：9:16\n{{Node person}}\n{{Node door}}\n{{Node person}}\n{{Node unknown}}',
            '画幅：9:16\n{{Node person}}\n{{Node person}}',
            '画幅：9:16\n{{Node door}}\n{{Node person}}\n{{Node door}}',
        ]:
            task = self.task(body, mediaNodeIds=['person', 'door'],
                             mediaTypes={'person': 'image', 'door': 'image'})
            with self.subTest(body=body), patch.object(gate, 'cli') as remote:
                with self.assertRaisesRegex(ValueError, 'Prompt references'):
                    self.invoke('check', task)
                remote.assert_not_called()

    def test_repeated_mentions_cannot_duplicate_media_node_ids(self):
        task = self.task('画幅：9:16\n{{Node person}}\n{{Node person}}',
                         mediaNodeIds=['person', 'person'])
        with patch.object(gate, 'cli') as remote:
            with self.assertRaisesRegex(ValueError, 'mediaNodeIds must be a unique array'):
                self.invoke('check', task)
            remote.assert_not_called()

    def audio_node(self, task, node):
        data = (self.root / task['audioReferences'][node]['path']).read_bytes()
        return {'nodeKey': node, 'data': {'type': 'audio', 'url': ['https://example.test/' + node],
                'resourceMeta': {'items': [{'kind': 'audio', 'hashSha1': hashlib.sha1(data).hexdigest()}]}}}

    def audio_responses(self, task):
        responses = self.node_responses(task)
        params = responses[1]['data']['params']
        ids = [node for node in task['mediaNodeIds'] if task['mediaTypes'][node] == 'audio']
        params['audioList'] = [{'nodeId': node, 'url': 'https://example.test/' + node} for node in ids]
        params['mixedListOrder'] = task['mediaNodeIds']
        responses[2]['edges'] = [{'source': node, 'target': task['videoNodeId']} for node in [*task['mediaNodeIds'], 'text']]
        return [*responses, *[self.audio_node(task, node) for node in ids]]

    def test_audio_limit_uses_measured_total_and_allows_exactly_15_seconds(self):
        task = self.audio_task()
        self.assertEqual(gate.validate_audio_references(self.root, task)['totalSeconds'], 15)
        task = self.audio_task((8, 7.001))
        for action in ['check', 'create', 'run']:
            with self.subTest(action=action), patch.object(gate, 'cli') as remote, self.assertRaisesRegex(ValueError, 'WAN_AUDIO_LIMIT'):
                self.invoke(action, task)
            remote.assert_not_called()
        self.assertNotIn('runDispatched', json.loads((self.root / 'task.json').read_text()))

    def test_audio_count_and_output_length_do_not_replace_reference_length(self):
        task = self.audio_task((8, 8), durationSeconds=3)
        with self.assertRaisesRegex(ValueError, 'WAN_AUDIO_LIMIT'):
            gate.validate_task(self.root, task)
        task = self.audio_task((5, 7), durationSeconds=30)
        gate.validate_task(self.root, task)
        self.assertEqual(gate.validate_audio_references(self.root, task)['totalSeconds'], 12)

    def test_wan_audio_limit_is_not_applied_to_other_models(self):
        task = self.audio_task((8, 8), model='Seedance 2.5（样片模式）')
        self.assertIsNone(gate.validate_audio_references(self.root, task))

    def test_magi_audio_limits_are_distinct_from_wan(self):
        task = self.audio_task((16, 14), model='MAGI-2')
        self.assertEqual(gate.validate_audio_references(self.root, task)['totalSeconds'], 30)
        for seconds in [(1.999,), (30.001,), (16, 15), (2,) * 6]:
            with self.subTest(seconds=seconds), self.assertRaisesRegex(ValueError, 'MAGI_AUDIO_LIMIT'):
                gate.validate_task(self.root, self.audio_task(seconds, model='MAGI-2'))

    def test_magi25_create_and_preflight_use_schema_settings_and_audio_limit(self):
        task = self.audio_task((10, 14.5), model='MAGI-2.5', resolution='1080p',
                               durationSeconds=20, connectTextNode=False)
        task.pop('textNodeId', None)
        task.pop('enableSound', None)
        self.assertEqual(gate.validate_audio_references(self.root, task)['totalSeconds'], 24.5)

        def create_response(args):
            if 'create' in args:
                return {'nodeKey': 'created-magi25'}
            node = args[1]
            if task['mediaTypes'][node] == 'audio':
                return self.audio_node(task, node)
            return {'nodeKey': node, 'data': {'type': 'image'}}

        with patch.object(gate, 'cli', side_effect=create_response) as remote:
            self.invoke('create', task)
        command = next(call.args[0] for call in remote.call_args_list if 'create' in call.args[0])
        settings = [command[i + 1] for i, arg in enumerate(command) if arg == '-s']
        self.assertEqual(settings, [
            'model=MAGI-2.5', 'modeType=mixed2video',
            'ratio=9:16', 'resolution=1080p', 'duration=20', 'count=1',
        ])
        self.assertFalse(any(item.startswith(('enableSound=', 'extendPrompt=')) for item in settings))
        self.assertNotIn('--run', command)

        task['videoNodeId'] = 'created-magi25'
        body = (self.root / task['promptPath']).read_text(encoding='utf-8')
        audio_ids = [n for n in task['mediaNodeIds'] if task['mediaTypes'][n] == 'audio']
        params = {
            'prompt': body, 'model': 'MAGI-2.5', 'modeType': 'mixed2video',
            'settings': {'ratio': '9:16', 'resolution': '1080p', 'duration': 20},
            'advancedSettings': None,
            'imageList': [{'nodeId': 'person'}],
            'audioList': [{'nodeId': n, 'url': 'https://example.test/' + n} for n in audio_ids],
            'mixedListOrder': task['mediaNodeIds'],
            'textList': [],
        }
        responses = [
            {'data': {'params': params}},
            {'edges': [{'source': n, 'target': 'created-magi25'} for n in task['mediaNodeIds']]},
            *[self.audio_node(task, n) for n in audio_ids],
        ]
        with patch.object(gate, 'cli', side_effect=responses):
            evidence = gate.preflight(self.root, task)
        self.assertEqual(evidence['settings'], {'resolution': '1080p', 'duration': 20, 'ratio': '9:16'})
        self.assertEqual(evidence['mediaAndEdges'], 'PASS')
        with self.assertRaisesRegex(ValueError, 'MAGI_AUDIO_LIMIT'):
            gate.validate_task(self.root, self.audio_task((16, 15), model='MAGI-2.5',
                                                          resolution='1080p', connectTextNode=False))

    def test_generated_audio_node_verifies_exact_sha256_url_when_sha1_omitted(self):
        task = self.audio_task((10,), model='MAGI-2.5', resolution='1080p',
                               durationSeconds=12, connectTextNode=False)
        task.pop('textNodeId', None)
        task.pop('enableSound', None)
        sha256 = task['audioReferences']['audio-0']['sha256']
        generated_node = {
            'nodeKey': 'audio-0',
            'data': {
                'type': 'audio',
                'url': [f'https://libtv-res.liblib.art/sd-gen-save-img/audio/{sha256}.wav'],
                'resourceMeta': {'items': [{'kind': 'audio', 'durationSec': 10.0}]},
            },
        }
        evidence = gate.validate_audio_references(self.root, task)
        with patch.object(gate, 'cli', side_effect=[{'nodeKey': 'person', 'data': {'type': 'image'}}, generated_node]):
            gate.validate_remote_audio(task, evidence)
        wrong_node = {
            'nodeKey': 'audio-0',
            'data': {
                'type': 'audio',
                'url': ['https://libtv-res.liblib.art/sd-gen-save-img/audio/' + ('0' * 64) + '.wav'],
                'resourceMeta': {'items': [{'kind': 'audio', 'durationSec': 10.0}]},
            },
        }
        with patch.object(gate, 'cli', side_effect=[{'nodeKey': 'person', 'data': {'type': 'image'}}, wrong_node]):
            with self.assertRaisesRegex(ValueError, 'cannot be matched'):
                gate.validate_remote_audio(task, evidence)

    def test_audio_duration_cannot_be_unknown_nonfinite_or_without_audio(self):
        task = self.audio_task((8,))
        path = self.root / task['audioReferences']['audio-0']['path']
        for probe in [{'streams': [], 'format': {'duration': '8'}},
                      {'streams': [{}], 'format': {}},
                      {'streams': [{}], 'format': {'duration': 'NaN'}},
                      {'streams': [{}], 'format': {'duration': '0'}}]:
            with self.subTest(probe=probe), patch.object(gate.subprocess, 'check_output', return_value=json.dumps(probe)):
                with self.assertRaises((ValueError, gate.InvalidOperation)):
                    gate.probe_audio_seconds(path)

    def test_missing_mapping_changed_file_and_cross_project_audio_are_blocked(self):
        task = self.audio_task((8,))
        for change in [{'audioReferences': {}}, {'mediaTypes': {}},
                       {'audioReferences': {'audio-0': {'path': '../other.wav', 'sha256': 'bad'}}}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                gate.validate_task(self.root, {**task, **change})
        (self.root / 'audio-0.wav').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            gate.validate_task(self.root, task)

    def test_audio_source_metadata_and_video_cache_are_verified_before_run(self):
        task = self.audio_task((8, 7), videoNodeId='video')
        with patch.object(gate, 'cli', side_effect=self.audio_responses(task)):
            self.assertEqual(gate.preflight(self.root, task)['audioReferences']['totalSeconds'], 15)
        for conflict in ['source-hash', 'missing-source-metadata', 'cached-url', 'mixed-url', 'wrong-type']:
            responses = self.audio_responses(task)
            params = responses[1]['data']['params']
            if conflict == 'source-hash':
                responses[3]['data']['resourceMeta']['items'][0]['hashSha1'] = 'changed'
            elif conflict == 'missing-source-metadata':
                del responses[3]['data']['resourceMeta']
            elif conflict == 'cached-url':
                params['audioList'][0]['url'] = 'https://example.test/stale'
            elif conflict == 'mixed-url':
                params['mixedList'] = [{'nodeId': node, 'mediaType': task['mediaTypes'][node], 'url': 'stale'} for node in task['mediaNodeIds']]
            else:
                params['imageList'].append(params['audioList'].pop())
            with self.subTest(conflict=conflict), patch.object(gate, 'cli', side_effect=responses), patch.object(gate, 'probe_audio_seconds', side_effect=lambda path: gate.Decimal(8 if path.stem == 'audio-0' else 7)), patch.object(gate.subprocess, 'run') as paid_run:
                with self.assertRaises(ValueError):
                    self.invoke('run', task)
                paid_run.assert_not_called()
                self.assertNotIn('runDispatched', json.loads((self.root / 'task.json').read_text()))

    def test_creation_verifies_actual_source_type_before_mutation(self):
        task = self.task()
        with patch.object(gate, 'cli', return_value={'nodeKey': 'person', 'data': {'type': 'audio'}}) as remote:
            with self.assertRaisesRegex(ValueError, 'Source node type'):
                self.invoke('create', task)
        self.assertFalse(any('create' in call.args[0] for call in remote.call_args_list))

    def invoke(self, action, task):
        (self.root / 'task.json').write_text(json.dumps(task), encoding='utf-8')
        with patch.object(sys, 'argv', [
            'video-format-gate.py', action, '--project-dir', str(self.root), '--task', 'task.json',
        ]), contextlib.redirect_stdout(io.StringIO()):
            gate.main()

    def node_responses(self, task, ratio=None):
        body = (self.root / task['promptPath']).read_text(encoding='utf-8')
        params = {
            'prompt': body, 'model': task['model'], 'modeType': 'mixed2video',
            'settings': {'ratio': ratio or self.lock['aspectRatio'], 'resolution': '720P',
                         'duration': 8, 'enableSound': 'on'},
            'advancedSettings': {'extendPrompt': 0},
            'imageList': [{'nodeId': 'person'}], 'mixedListOrder': ['person'],
        }
        return [
            {'data': {'content': [body]}}, {'data': {'params': params}},
            {'edges': [{'source': node, 'target': task['videoNodeId']} for node in ['person', 'text']]},
        ]

    def test_seedance_draft_uses_schema_without_wan_extension(self):
        task = self.task(model='Seedance 2.5（样片模式）', resolution='480p')
        with patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
            self.invoke('create', task)
        command = remote.call_args.args[0]
        self.assertNotIn('extendPrompt=0', command)
        self.assertIn('resolution=480p', command)
        task['videoNodeId'] = 'created'
        responses = self.node_responses(task)
        params = responses[1]['data']['params']
        params['settings']['resolution'] = '480p'
        params['advancedSettings'] = {'autoCompliance': 1}
        with patch.object(gate, 'cli', side_effect=responses):
            gate.preflight(self.root, task)
        params['advancedSettings']['extendPrompt'] = 0
        with patch.object(gate, 'cli', side_effect=responses), self.assertRaisesRegex(ValueError, 'Unsupported'):
            gate.preflight(self.root, task)

    def test_text_voice_container_keeps_lock_dialogue_and_zero_media(self):
        task = self.task('画幅：9:16\n声音样本', model='即梦1.5 Pro',
                         modeType='text2video', mediaNodeIds=[], mediaTypes={})
        with patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
            self.invoke('create', task)
        self.dialogue_check.assert_called()
        command = remote.call_args.args[0]
        self.assertIn('modeType=text2video', command)
        self.assertIn('ratio=9:16', command)
        self.assertNotIn('extendPrompt=0', command)
        task['videoNodeId'] = 'created'
        responses = self.node_responses(task)
        params = responses[1]['data']['params']
        params.update(model='seedance-1.5-pro', modeType='text2video', imageList=[], advancedSettings={})
        del params['mixedListOrder']
        responses[2]['edges'] = [{'source': 'text', 'target': 'created'}]
        schema = {'modality': 'video', 'modelKey': 'seedance-1.5-pro'}
        with patch.object(gate, 'cli', side_effect=[*responses, schema]):
            gate.preflight(self.root, task)
        for change in [{'modeType': 'mixed2video'}, {'model': 'different-model'}]:
            wrong = {**params, **change}
            bad = [responses[0], {'data': {'params': wrong}}, responses[2], schema]
            with patch.object(gate, 'cli', side_effect=bad), self.assertRaises(ValueError):
                gate.preflight(self.root, task)
        with self.assertRaisesRegex(ValueError, 'must not contain media'):
            gate.validate_task(self.root, {**task, 'mediaNodeIds': ['unexpected-image']})

    def endpoint_task(self):
        refs = {}
        for node, role in [('start', 'first-frame'), ('end', 'last-frame')]:
            path = self.root / (node + '.png')
            path.write_bytes(node.encode())
            refs[node] = {'path': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                          'role': role, 'approval': {'confirmed': True, 'source': 'user message',
                                                   'quote': 'use these two frames'}}
        return self.task('画幅：9:16\n{{Node start}}\n{{Node end}}', modeType='frames2video',
                         mediaNodeIds=['start', 'end'], mediaTypes={'start': 'image', 'end': 'image'},
                         frameReferences=refs, enableSound='off', videoNodeId='video')

    def test_endpoints_require_approved_ordered_local_bytes(self):
        task = self.endpoint_task()
        probe = json.dumps({'streams': [{'width': 720, 'height': 1280}]})
        with patch.object(gate.subprocess, 'check_output', return_value=probe):
            gate.validate_task(self.root, task)
            task['frameReferences']['start']['approval']['confirmed'] = False
            with self.assertRaisesRegex(ValueError, 'approval'):
                gate.validate_task(self.root, task)
            task['frameReferences']['start']['approval']['confirmed'] = True
            task['mediaNodeIds'].reverse()
            with self.assertRaisesRegex(ValueError, 'references|order'):
                gate.validate_task(self.root, task)
            task['mediaNodeIds'].reverse()
            (self.root / 'end.png').write_bytes(b'changed after approval')
            with self.assertRaisesRegex(ValueError, 'hash mismatch'):
                gate.validate_task(self.root, task)

    def test_endpoint_preflight_checks_order_source_cache_and_silent_setting(self):
        task = self.endpoint_task()
        probe = json.dumps({'streams': [{'width': 720, 'height': 1280}]})
        def responses():
            result = self.node_responses(task)
            params = result[1]['data']['params']
            params.update(modeType='frames2video', imageList=[
                {'nodeId': n, 'url': 'https://example.test/' + n} for n in task['mediaNodeIds']])
            params.pop('mixedListOrder')
            params['settings']['enableSound'] = 'off'
            result[2]['edges'] = [{'source': n, 'target': 'video'} for n in ['text', 'start', 'end']]
            for node in task['mediaNodeIds']:
                result.append({'nodeKey': node, 'data': {'type': 'image',
                    'url': ['https://example.test/' + node], 'resourceMeta': {'items': [
                        {'kind': 'image', 'hashSha1': hashlib.sha1(node.encode()).hexdigest()}]}}})
            return result
        with patch.object(gate.subprocess, 'check_output', return_value=probe):
            with patch.object(gate, 'cli', side_effect=responses()):
                self.assertEqual(gate.preflight(self.root, task)['settings']['enableSound'], 'off')
            for conflict in ['reversed', 'stale-url', 'source-bytes']:
                data = responses()
                if conflict == 'reversed':
                    data[1]['data']['params']['imageList'].reverse()
                elif conflict == 'stale-url':
                    data[1]['data']['params']['imageList'][0]['url'] = 'stale'
                else:
                    data[3]['data']['resourceMeta']['items'][0]['hashSha1'] = 'changed'
                with self.subTest(conflict=conflict), patch.object(gate, 'cli', side_effect=data):
                    with self.assertRaises(ValueError):
                        gate.preflight(self.root, task)

    def test_silent_setting_cannot_drop_confirmed_dialogue(self):
        task = self.task(enableSound='off')
        self.dialogue_check.return_value = {'lineIds': ['D01']}
        with self.assertRaisesRegex(ValueError, 'sound off'):
            gate.validate_task(self.root, task)

    def test_frame_integer_pixel_rounding_does_not_relax_video_output_lock(self):
        task = self.endpoint_task()
        for width, height, valid in [(941, 1672, True), (720, 1280, True),
                                      (942, 1672, False), (1280, 720, False)]:
            probe = json.dumps({'streams': [{'width': width, 'height': height}]})
            with self.subTest(size=(width, height)), patch.object(gate.subprocess, 'check_output', return_value=probe):
                if valid:
                    gate.validate_task(self.root, task)
                else:
                    with self.assertRaisesRegex(ValueError, 'aspect ratio'):
                        gate.validate_task(self.root, task)
        with self.assertRaises(ValueError):
            gate.check_dimensions(self.lock, 941, 1672)

    def test_landscape_frame_integer_pixel_rounding_preserves_approved_pixels(self):
        task = self.endpoint_task()
        landscape = {**self.lock, 'orientation': 'landscape', 'aspectRatio': '16:9',
                     'timelineWidth': 1920, 'timelineHeight': 1080}
        with patch.object(gate, 'load_lock', return_value=landscape):
            for width, height, valid in [(1672, 941, True), (1280, 720, True),
                                          (1672, 942, False), (1670, 941, False),
                                          (720, 1280, False)]:
                probe = json.dumps({'streams': [{'width': width, 'height': height}]})
                with self.subTest(size=(width, height)), patch.object(gate.subprocess, 'check_output', return_value=probe):
                    if valid:
                        gate.validate_frame_references(self.root, task)
                    else:
                        with self.assertRaisesRegex(ValueError, 'aspect ratio'):
                            gate.validate_frame_references(self.root, task)
        with self.assertRaises(ValueError):
            gate.check_dimensions(landscape, 1672, 941)

    def test_start_frame_only_keeps_approval_and_cannot_sneak_in_a_last_frame(self):
        task = self.endpoint_task()
        task['mediaNodeIds'] = ['start']
        task['mediaTypes'] = {'start': 'image'}
        task['frameReferences'].pop('end')
        task = self.task('画幅：9:16\n{{Node start}}', **task)
        # task() writes the supplied body before applying the other fields.
        task['promptSha256'] = hashlib.sha256((self.root / 'prompt.md').read_bytes()).hexdigest()
        probe = json.dumps({'streams': [{'width': 720, 'height': 1280}]})
        with patch.object(gate.subprocess, 'check_output', return_value=probe):
            self.assertEqual(len(gate.validate_frame_references(self.root, task)), 1)
            task['frameReferences']['start']['role'] = 'last-frame'
            with self.assertRaisesRegex(ValueError, 'role/order'):
                gate.validate_task(self.root, task)
            task['frameReferences']['start']['role'] = 'first-frame'
            task['frameReferences']['end'] = {}
            with self.assertRaisesRegex(ValueError, 'mapped'):
                gate.validate_task(self.root, task)

    def frames_audio_task(self, endpoints=('start',), seconds=(5, 5)):
        frames = self.endpoint_task()['frameReferences']
        audio = self.audio_task(seconds)
        audio_ids = list(audio['audioReferences'])
        # Interleave sounds with endpoints to prove only image order controls
        # first/last frames; overall prompt order still matches every input.
        ids = [audio_ids[0], endpoints[0], *audio_ids[1:], *endpoints[1:]]
        return self.task('画幅：9:16\n' + '\n'.join('{{Node ' + n + '}}' for n in ids),
                         model='Seedance 2.5', modeType='frames2video',
                         mediaNodeIds=ids,
                         mediaTypes={n: 'image' if n in endpoints else 'audio' for n in ids},
                         frameReferences={n: frames[n] for n in endpoints},
                         audioReferences=audio['audioReferences'], enableSound='on', videoNodeId='video')

    def frame_audio_responses(self, task):
        result = self.node_responses(task)
        params = result[1]['data']['params']
        image_ids = [n for n in task['mediaNodeIds'] if task['mediaTypes'][n] == 'image']
        audio_ids = [n for n in task['mediaNodeIds'] if task['mediaTypes'][n] == 'audio']
        params.update(modeType='frames2video', advancedSettings={},
                      imageList=[{'nodeId': n, 'url': 'https://example.test/' + n} for n in image_ids],
                      audioList=[{'nodeId': n, 'url': 'https://example.test/' + n} for n in audio_ids])
        params.pop('mixedListOrder')
        result[2]['edges'] = [{'source': n, 'target': 'video'} for n in ['text', *task['mediaNodeIds']]]
        result.extend(self.audio_node(task, n) for n in audio_ids)
        result.extend({'nodeKey': n, 'data': {'type': 'image', 'url': ['https://example.test/' + n],
            'resourceMeta': {'items': [{'kind': 'image', 'hashSha1': hashlib.sha1(n.encode()).hexdigest()}]}}}
            for n in image_ids)
        return result

    def frame_probe(self, command, **kwargs):
        if pathlib.Path(command[-1]).suffix == '.png':
            return json.dumps({'streams': [{'width': 720, 'height': 1280}]})
        return self.real_check_output(command, **kwargs)

    def test_frames_keep_one_or_two_endpoints_with_independently_audited_voice_inputs(self):
        self.real_check_output = gate.subprocess.check_output
        for endpoints in [('start',), ('start', 'end')]:
            # Seedance has no Wan 15-second cumulative reference limit.
            task = self.frames_audio_task(endpoints, seconds=(8, 8))
            with self.subTest(endpoints=endpoints), patch.object(gate.subprocess, 'check_output', side_effect=self.frame_probe):
                if len(endpoints) == 1:
                    with self.assertRaisesRegex(ValueError, 'Single-image opening frame'):
                        gate.validate_task(self.root, task)
                    continue
                gate.validate_task(self.root, task)
                with patch.object(gate, 'cli', side_effect=self.frame_audio_responses(task)):
                    evidence = gate.preflight(self.root, task)
                self.assertEqual([x['nodeId'] for x in evidence['frameReferences']], list(endpoints))
                self.assertEqual(evidence['audioReferences']['totalSeconds'], 16)
                self.assertIsNone(evidence['audioReferences']['limitSeconds'])
                sources = {node['nodeKey']: node for node in self.frame_audio_responses(task)[3:]}
                def create_response(args):
                    return {'nodeKey': 'created'} if 'create' in args else sources[args[1]]
                with patch.object(gate, 'cli', side_effect=create_response) as remote:
                    self.invoke('create', {k: v for k, v in task.items() if k != 'videoNodeId'})
                command = next(call.args[0] for call in remote.call_args_list if 'create' in call.args[0])
                self.assertIn('modeType=frames2video', command)
                self.assertIn('enableSound=on', command)
                self.assertNotIn('--run', command)
                self.assertEqual([command[i + 1] for i, value in enumerate(command) if value == '--left'],
                                 list(task['mediaNodeIds']))

    def test_frames_voice_inputs_cannot_bypass_endpoint_or_local_audio_validation(self):
        self.real_check_output = gate.subprocess.check_output
        for conflict in ['missing-audio', 'audio-as-endpoint', 'wrong-role', 'unapproved',
                         'changed-frame', 'changed-audio', 'unknown-type', 'extra-image', 'no-image']:
            task = self.frames_audio_task()
            if conflict == 'missing-audio':
                task['audioReferences'].pop('audio-1')
            elif conflict == 'audio-as-endpoint':
                task['frameReferences']['audio-0'] = task['frameReferences']['start']
            elif conflict == 'wrong-role':
                task['frameReferences']['start']['role'] = 'last-frame'
            elif conflict == 'unapproved':
                task['frameReferences']['start']['approval']['confirmed'] = False
            elif conflict == 'changed-frame':
                (self.root / 'start.png').write_bytes(b'changed')
            elif conflict == 'changed-audio':
                (self.root / 'audio-1.wav').write_bytes(b'changed')
            elif conflict == 'unknown-type':
                task['mediaTypes']['audio-1'] = 'video'
            elif conflict == 'extra-image':
                task['mediaTypes']['audio-1'] = 'image'
            else:
                task['mediaTypes']['start'] = 'audio'
            with self.subTest(conflict=conflict), patch.object(gate.subprocess, 'check_output', side_effect=self.frame_probe), patch.object(gate, 'cli') as remote:
                with self.assertRaises(ValueError):
                    self.invoke('create', {k: v for k, v in task.items() if k != 'videoNodeId'})
                remote.assert_not_called()

    def test_frames_voice_preflight_rejects_wrong_endpoints_audio_cache_types_and_edges(self):
        self.real_check_output = gate.subprocess.check_output
        for conflict in ['reversed-frames', 'wrong-type', 'missing-edge', 'audio-hash', 'audio-url', 'frame-url']:
            task = self.frames_audio_task(('start', 'end'))
            responses = self.frame_audio_responses(task)
            params = responses[1]['data']['params']
            if conflict == 'reversed-frames':
                params['imageList'].reverse()
            elif conflict == 'wrong-type':
                params['imageList'].append(params['audioList'].pop())
            elif conflict == 'missing-edge':
                responses[2]['edges'].pop()
            elif conflict == 'audio-hash':
                responses[3]['data']['resourceMeta']['items'][0]['hashSha1'] = 'wrong'
            elif conflict == 'audio-url':
                params['audioList'][0]['url'] = 'stale'
            else:
                params['imageList'][0]['url'] = 'stale'
            with self.subTest(conflict=conflict), patch.object(gate.subprocess, 'check_output', side_effect=self.frame_probe), patch.object(gate, 'probe_audio_seconds', return_value=gate.Decimal(5)), patch.object(gate, 'cli', side_effect=responses), patch.object(gate.subprocess, 'run') as paid_run:
                with self.assertRaises(ValueError):
                    self.invoke('run', task)
                paid_run.assert_not_called()
                self.assertNotIn('runDispatched', json.loads((self.root / 'task.json').read_text()))

    def test_missing_lock_has_no_default(self):
        (self.root / 'PRODUCTION_RULES.md').write_text('no format', encoding='utf-8')
        with self.assertRaises(ValueError):
            gate.load_lock(self.root)

    def test_duplicate_markers_including_malformed_second_block_are_blocked(self):
        for suffix in ['\n<!-- VIDEO_FORMAT_LOCK -->\ninvalid',
                       '\n<!-- VIDEO_FORMAT_LOCK -->\n```json\n{}\n```']:
            with self.subTest(suffix=suffix):
                self.write_lock(suffix)
                with self.assertRaisesRegex(ValueError, 'Exactly one'):
                    gate.load_lock(self.root)

    def test_duplicate_json_keys_are_not_silently_overridden(self):
        text = '<!-- VIDEO_FORMAT_LOCK -->\n```json\n{"orientation":"landscape",' + json.dumps(self.lock)[1:] + '\n```'
        (self.root / 'PRODUCTION_RULES.md').write_text(text, encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON key'):
            gate.load_lock(self.root)

    def test_portrait_and_landscape_locks(self):
        gate.check_dimensions(gate.load_lock(self.root), 720, 1280)
        with self.assertRaises(ValueError):
            gate.check_dimensions(self.lock, 1280, 720)
        self.lock.update(orientation='landscape', aspectRatio='16:9', timelineWidth=1920, timelineHeight=1080)
        self.write_lock()
        gate.check_dimensions(gate.load_lock(self.root), 1280, 720)
        with self.assertRaises(ValueError):
            gate.check_dimensions(self.lock, 720, 1280)

    def test_invalid_or_unlocked_schema_is_blocked(self):
        cases = [
            {'locked': False}, {'locked': 'true'}, {'orientation': 'auto'}, {'orientation': {}}, {'aspectRatio': '16:9'},
            {'timelineWidth': True}, {'timelineWidth': 0}, {'timelineHeight': 1080},
            {'canvasIds': 'drama-canvas'}, {'canvasIds': ['drama-canvas', 'drama-canvas']},
            {'canvasIds': ['']}, {'canvasIds': [False]}, {'authority': True}, {'authority': '  '},
        ]
        original = dict(self.lock)
        for invalid in cases:
            with self.subTest(invalid=invalid):
                self.lock = {**original, **invalid}
                self.write_lock()
                with self.assertRaises((ValueError, KeyError)):
                    gate.load_lock(self.root)

    def test_new_project_can_lock_format_before_canvas_but_cannot_create_video(self):
        self.lock['canvasIds'] = []
        self.write_lock()
        self.assertEqual(gate.load_lock(self.root)['aspectRatio'], '9:16')
        with patch.object(gate, 'cli') as remote:
            with self.assertRaisesRegex(ValueError, 'Canvas'):
                self.invoke('create', self.task())
            remote.assert_not_called()

    def test_canvas_binding_is_exact(self):
        for canvas in ['drama', 'another-drama', '', None]:
            with self.subTest(canvas=canvas), self.assertRaisesRegex(ValueError, 'Canvas'):
                gate.validate_task(self.root, self.task(projectUuid=canvas))

    def test_prompt_must_declare_one_matching_ratio(self):
        for body in ['竖屏\n{{Node person}}', '画幅：16:9\n{{Node person}}',
                     '{{Node person}}：参考图画幅：9:16',
                     '画幅：9:16\n画幅：9:16\n{{Node person}}']:
            with self.subTest(body=body), self.assertRaisesRegex(ValueError, 'aspect ratio'):
                gate.validate_task(self.root, self.task(body))

    def test_conflicting_output_orientation_or_ratio_in_body_is_blocked(self):
        for extra in ['横屏电影', '输出比例：16:9', '画幅16:9', '输出方向：landscape',
                      '视频画幅：16：9', '横屏 {{Node person}}']:
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, 'Conflicting|aspect ratio'):
                gate.validate_task(self.root, self.task('画幅：9:16\n' + extra + '\n{{Node person}}'))

    def test_scene_reference_orientation_does_not_override_video_format(self):
        body = '画幅：9:16；禁止横屏\n- {{Node person}}：横屏场景母版，画幅：16:9。'
        gate.validate_task(self.root, self.task(body))

    def test_in_scene_vertical_smartphone_is_allowed_in_landscape_drama_while_output_conflict_blocks(self):
        landscape = {**self.lock, 'orientation': 'landscape', 'aspectRatio': '16:9',
                     'timelineWidth': 1920, 'timelineHeight': 1080}
        valid_body = (
            '**总时长：10秒｜画幅：16:9｜无字幕**\n'
            '- {{Mixed 1}}｜黑色钛金属手机｜参考图用于锁定斜靠水泥台沿的物理竖屏智能手机\n'
            '画面与动作：台沿斜靠一部黑色钛金属物理竖屏智能手机（手机顶部听筒朝上呈标准纵向竖屏姿态，严禁横屏或侧立）；'
            '亮起的纵向竖屏顶部弹出通知，下方竖屏手机反射冷白微光，纵向竖屏冷白微光映亮雪粒。\n'
        )
        gate.validate_prompt_format(valid_body, landscape)
        for bad in [
            '画幅：16:9\n做成竖屏视频',
            '画幅：16:9\n竖屏短剧构图',
            '画幅：16:9\n采用竖屏拍摄',
            '画幅：16:9\n输出方向：portrait',
            '画幅：16:9\n- {{Mixed 1}}｜参考图｜视频生成竖屏',
        ]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'Conflicting'):
                gate.validate_prompt_format(bad, landscape)

    def test_video_direction_cannot_be_hidden_in_reference_line(self):
        body = '画幅：9:16\n- {{Node person}}：视频采用横屏。'
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            gate.validate_task(self.root, self.task(body))

    def test_non_object_tasks_are_rejected_before_remote_calls(self):
        for task in [[], 'portrait', None, True]:
            with self.subTest(task=task), patch.object(gate, 'cli') as remote:
                with self.assertRaisesRegex(ValueError, 'Task must'):
                    self.invoke('create', task)
                remote.assert_not_called()

    def test_task_metadata_cannot_override_project_format(self):
        for field, value in [('ratio', '16:9'), ('aspectRatio', '16:9'), ('orientation', 'landscape')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'conflicts'):
                gate.validate_task(self.root, self.task(**{field: value}))

    def test_validated_dialogue_is_required_by_shared_task_validator(self):
        task = self.task()
        gate.validate_task(self.root, task)
        self.dialogue_check.assert_called_once_with(self.root, task, (self.root / 'prompt.md').read_text())

    def test_missing_dialogue_lock_blocks_create_and_run_before_remote_call(self):
        self.dialogue_patch.stop()
        for action in ['create', 'run']:
            with self.subTest(action=action), patch.object(gate, 'cli') as remote, patch.object(gate.subprocess, 'run') as process:
                with self.assertRaises(ValueError):
                    self.invoke(action, self.task())
                remote.assert_not_called()
                process.assert_not_called()

    def test_missing_format_lock_blocks_create_and_run_before_remote_call(self):
        (self.root / 'PRODUCTION_RULES.md').write_text('no format', encoding='utf-8')
        for action in ['create', 'run']:
            with self.subTest(action=action), patch.object(gate, 'cli') as remote, patch.object(gate.subprocess, 'run') as process:
                with self.assertRaises(ValueError):
                    self.invoke(action, self.task())
                remote.assert_not_called()
                process.assert_not_called()

    def test_wrong_ratio_blocks_create_and_run_before_remote_call(self):
        for action in ['create', 'run']:
            with self.subTest(action=action), patch.object(gate, 'cli') as remote, patch.object(gate.subprocess, 'run') as process:
                with self.assertRaises(ValueError):
                    self.invoke(action, self.task(ratio='16:9'))
                remote.assert_not_called()
                process.assert_not_called()

    def test_creation_parameters_come_from_lock_for_both_orientations(self):
        for orientation, ratio, width, height in [('portrait', '9:16', 1080, 1920), ('landscape', '16:9', 1920, 1080)]:
            with self.subTest(orientation=orientation):
                self.lock.update(orientation=orientation, aspectRatio=ratio, timelineWidth=width, timelineHeight=height)
                self.write_lock()
                with patch.object(gate, 'cli', side_effect=lambda args: {'nodeKey': 'created'} if 'create' in args else {'nodeKey': 'person', 'data': {'type': 'image'}}) as remote:
                    self.invoke('create', self.task())
                command = remote.call_args.args[0]
                self.assertEqual([item for item in command if item.startswith('ratio=')], ['ratio=' + ratio])
                self.assertNotIn('--run', command)
                self.assertEqual(json.loads((self.root / 'task.json').read_text())['videoNodeId'], 'created')

    def test_live_node_wrong_ratio_blocks_paid_run(self):
        for orientation, ratio, wrong, width, height in [('portrait', '9:16', '16:9', 1080, 1920), ('landscape', '16:9', '9:16', 1920, 1080)]:
            with self.subTest(orientation=orientation):
                self.lock.update(orientation=orientation, aspectRatio=ratio, timelineWidth=width, timelineHeight=height)
                self.write_lock()
                task = self.task(videoNodeId='video')
                with patch.object(gate, 'cli', side_effect=self.node_responses(task, wrong)), patch.object(gate.subprocess, 'run') as process:
                    with self.assertRaisesRegex(ValueError, 'Node settings'):
                        self.invoke('run', task)
                    process.assert_not_called()
                self.assertNotIn('runDispatched', json.loads((self.root / 'task.json').read_text()))

    def test_live_prompt_change_blocks_paid_run(self):
        task = self.task(videoNodeId='video')
        responses = self.node_responses(task)
        responses[1]['data']['params']['prompt'] += '\n横屏'
        with patch.object(gate, 'cli', side_effect=responses), patch.object(gate.subprocess, 'run') as process:
            with self.assertRaisesRegex(ValueError, 'prompt mismatch'):
                self.invoke('run', task)
            process.assert_not_called()

    def test_matching_preflight_records_three_identical_prompt_hashes(self):
        task = self.task(videoNodeId='video')
        with patch.object(gate, 'cli', side_effect=self.node_responses(task)):
            evidence = gate.preflight(self.root, task)
        self.assertEqual(evidence['threePromptSha256'], [task['promptSha256']] * 3)
        self.assertEqual(evidence['settings']['ratio'], '9:16')

    def test_seedance26_direct_prompt_binds_only_media_and_checks_both_bodies(self):
        for model in ('Seedance 2.6', 'star-video2.6'):
            task = self.audio_task((1,), model=model, modeType='mixed2video', connectTextNode=False)
            del task['textNodeId']
            with self.subTest(model=model), patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
                self.invoke('check', task)
                remote.assert_not_called()
                self.invoke('create', task)
                command = remote.call_args.args[0]
                self.assertEqual([command[i + 1] for i, flag in enumerate(command) if flag == '--left'],
                                 ['person', 'audio-0'])
                self.assertEqual(command[command.index('--prompt') + 1], (self.root / 'prompt.md').read_text())
                self.assertNotIn('--run', command)
                self.dialogue_check.assert_called()
            task['videoNodeId'] = 'created'
            _, video, graph, _ = self.audio_responses(task)
            graph['edges'] = [e for e in graph['edges'] if e['source'] != 'text']
            video['data']['params'].update(advancedSettings={}, textList=[])
            with patch.object(gate, 'cli', side_effect=[video, graph]) as remote:
                evidence = gate.preflight(self.root, task)
                self.assertEqual(remote.call_args_list[0].args[0][1], 'created')
                self.assertEqual(evidence['twoPromptSha256'], [task['promptSha256']] * 2)
                self.assertNotIn('threePromptSha256', evidence)

    def test_direct_prompt_requires_explicit_valid_opt_out_across_models(self):
        task = self.task(model='HappyWan', connectTextNode=False)
        del task['textNodeId']
        for change in ({'textNodeId': 'person'}, {'textNodeId': None}, {'textNodeId': ''},
                       {'textList': [{'nodeId': 'text'}]},
                       {'mediaTypes': {'person': 'text'}}, {'mediaTypes': {}},
                       {'connectTextNode': 'false'}, {'connectTextNode': 0}, {'connectTextNode': None},
                       {'connectTextNode': True}):
            with self.subTest(change=change), patch.object(gate, 'cli') as remote:
                with self.assertRaisesRegex(ValueError, 'connectTextNode|textNodeId'):
                    self.invoke('check', {**task, **change})
                remote.assert_not_called()
        del task['connectTextNode']
        with patch.object(gate, 'cli') as remote:
            with self.assertRaisesRegex(ValueError, 'textNodeId'):
                self.invoke('create', task)
            with self.assertRaisesRegex(ValueError, 'textNodeId'):
                gate.preflight(self.root, task)
            remote.assert_not_called()

    def test_create_strictly_prohibits_connected_text_nodes(self):
        # Explicit connectTextNode=True is blocked before any remote CLI call.
        for model in ('HappyWan', 'Seedance 2.6', 'Seedance 2.5', 'Wan 3.0', 'MAGI-2'):
            task = self.task(model=model, connectTextNode=True)
            with self.subTest(model=model), patch.object(gate, 'cli') as remote:
                with self.assertRaisesRegex(ValueError, 'prohibited'):
                    self.invoke('create', task)
                remote.assert_not_called()
        # Omitting connectTextNode still never wires textNodeId into --left and persists False.
        task = self.task(model='HappyWan')
        with patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
            self.invoke('create', task)
        command = remote.call_args.args[0]
        self.assertEqual([command[i + 1] for i, arg in enumerate(command) if arg == '--left'], ['person'])
        saved = json.loads((self.root / 'task.json').read_text())
        self.assertIs(saved['connectTextNode'], False)
        self.assertEqual(saved['videoNodeId'], 'created')

    def test_seedance26_default_keeps_text_binding(self):
        for option in ({}, {'connectTextNode': True}):
            task = self.task(model='Seedance 2.6', videoNodeId='video', **option)
            responses = self.node_responses(task)
            responses[1]['data']['params']['advancedSettings'] = {}
            with self.subTest(option=option), patch.object(gate, 'cli', side_effect=responses):
                evidence = gate.preflight(self.root, task)
                self.assertEqual(evidence['threePromptSha256'], [task['promptSha256']] * 3)

    def test_seedance26_direct_prompt_blocks_stale_text_edges_and_media_changes(self):
        task = self.task(model='Seedance 2.6', connectTextNode=False, videoNodeId='video')
        del task['textNodeId']
        for change, error in [('prompt', 'prompt mismatch'), ('textList', 'Stale textList'),
                              ('edge', 'graph edges'), ('mixedListOrder', 'reference order'),
                              ('wrongType', 'media types differ')]:
            _, video, graph = self.node_responses(task)
            params = video['data']['params']
            params['advancedSettings'] = {}
            if change != 'edge':
                graph['edges'] = [e for e in graph['edges'] if e['source'] != 'text']
            if change == 'prompt':
                params['prompt'] += 'duplicate'
            elif change == 'textList':
                params['textList'] = [{'nodeId': 'stale-text'}]
            elif change == 'wrongType':
                params['audioList'] = params.pop('imageList')
            elif change == 'mixedListOrder':
                params['mixedListOrder'] = []
            with self.subTest(change=change), patch.object(gate, 'cli', side_effect=[video, graph]), \
                    patch.object(gate.subprocess, 'run') as paid_run:
                with self.assertRaisesRegex(ValueError, error):
                    self.invoke('run', task)
                paid_run.assert_not_called()
                self.assertNotIn('runDispatched', json.loads((self.root / 'task.json').read_text()))

    def test_kling_creation_omits_unsupported_sound_and_extension(self):
        task = self.task(model='可灵 4.0', resolution='720p', durationSeconds=30)
        with patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
            self.invoke('create', task)
        command = remote.call_args.args[0]
        self.assertIn('resolution=720p', command)
        self.assertFalse(any(item.startswith(('enableSound=', 'extendPrompt=')) for item in command))
        self.assertNotIn('--run', command)

    def test_magi_creation_only_sends_supported_parameters(self):
        task = self.task(model='MAGI-2', resolution='1080p')

        def response(args):
            if 'create' in args:
                return {'nodeKey': 'created'}
            return {'nodeKey': 'person', 'data': {'type': 'image'}}

        with patch.object(gate, 'cli', side_effect=response) as remote:
            self.invoke('create', task)
        command = remote.call_args.args[0]
        settings = [command[i + 1] for i, arg in enumerate(command) if arg == '-s']
        self.assertEqual(settings, ['model=MAGI-2', 'modeType=mixed2video',
                                    'ratio=9:16', 'resolution=1080p', 'duration=8', 'count=1'])
        self.assertNotIn('--run', command)

    def test_magi_preflight_requires_byte_identical_prompt(self):
        task = self.task('画幅：9:16\n{{Node person}}\n', model='MAGI-2',
                         resolution='1080p', videoNodeId='video')
        responses = self.node_responses(task)
        params = responses[1]['data']['params']
        del params['settings']['enableSound']
        params['settings']['resolution'] = task['resolution']
        params['advancedSettings'] = {}
        responses[0]['data']['content'] = params['prompt'].split('\n')
        with patch.object(gate, 'cli', side_effect=responses):
            self.assertEqual(gate.preflight(self.root, task)['threePromptSha256'], [task['promptSha256']] * 3)
        params['prompt'] = params['prompt'].removesuffix('\n')
        with patch.object(gate, 'cli', side_effect=responses), self.assertRaisesRegex(ValueError, 'prompt mismatch'):
            gate.preflight(self.root, task)

    def test_seedance_detached_text_create_keeps_prompt_and_only_connects_media(self):
        task = self.task(model='Seedance 2.6', connectTextNode=False)
        with patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
            self.invoke('check', task)
            remote.assert_not_called()
            self.invoke('create', task)
        command = remote.call_args.args[0]
        self.assertEqual([command[i + 1] for i, arg in enumerate(command) if arg == '--left'], ['person'])
        self.assertEqual(command[command.index('--prompt') + 1], (self.root / 'prompt.md').read_text())
        self.assertNotIn('--run', command)

    def test_direct_prompt_without_text_node_works_across_non_kling_models(self):
        for model in ('HappyWan', 'Seedance 2.5', 'Seedance 2.6', 'MAGI-2'):
            task = self.task(model=model, resolution='1080p' if model == 'MAGI-2' else '720P', connectTextNode=False)
            del task['textNodeId']
            def response(args):
                if 'create' in args:
                    return {'nodeKey': 'created'}
                return {'nodeKey': 'person', 'data': {'type': 'image'}}
            with self.subTest(model=model), patch.object(gate, 'cli', side_effect=response) as remote:
                self.invoke('create', task)
                command = next(call.args[0] for call in remote.call_args_list if 'create' in call.args[0])
                self.assertEqual([command[i + 1] for i, arg in enumerate(command) if arg == '--left'], ['person'])
                self.assertNotIn('text', command)
            task['videoNodeId'] = 'created'
            _, video, graph = self.node_responses(task)
            graph['edges'] = [{'source': 'person', 'target': 'created'}]
            params = video['data']['params']
            params['advancedSettings'] = {}
            params['textList'] = []
            if model == 'MAGI-2':
                del params['settings']['enableSound']
                params['settings']['resolution'] = '1080p'
            with self.subTest(preflight=model), patch.object(gate, 'cli', side_effect=[video, graph]):
                evidence = gate.preflight(self.root, task)
                self.assertEqual(evidence['twoPromptSha256'], [task['promptSha256']] * 2)
                self.assertNotIn('threePromptSha256', evidence)

    def test_seedance_detached_text_still_checks_three_prompts_and_rejects_text_inputs(self):
        task = self.task(model='Seedance 2.6', connectTextNode=False, videoNodeId='video')
        responses = self.node_responses(task)
        params = responses[1]['data']['params']
        params['advancedSettings'] = {}
        params['textList'] = []
        edges = responses[2]['edges']
        text_edge = edges.pop()
        with patch.object(gate, 'cli', side_effect=responses):
            evidence = gate.preflight(self.root, task)
            self.assertEqual(evidence['threePromptSha256'], [task['promptSha256']] * 3)
            self.assertNotIn('twoPromptSha256', evidence)
        for target, field, value, error in [
            (responses[0]['data'], 'content', ['changed'], 'prompt mismatch'),
            (params, 'textList', [{'nodeId': 'text'}], 'textList'),
            (responses[2], 'edges', edges + [text_edge], 'graph edges'),
        ]:
            with self.subTest(field=field), patch.dict(target, {field: value}), patch.object(gate, 'cli', side_effect=responses):
                with self.assertRaisesRegex(ValueError, error):
                    gate.preflight(self.root, task)

    def test_seedance_requires_text_edge_unless_explicitly_detached(self):
        for options in ({}, {'connectTextNode': True}):
            task = self.task(model='Seedance 2.6', videoNodeId='video', **options)
            responses = self.node_responses(task)
            responses[1]['data']['params']['advancedSettings'] = {}
            responses[2]['edges'] = [{'source': 'person', 'target': 'video'}]
            with self.subTest(options=options), patch.object(gate, 'cli', side_effect=responses):
                with self.assertRaisesRegex(ValueError, 'graph edges'):
                    gate.preflight(self.root, task)

    def test_seedance25_creation_preserves_sound_without_wan_extension(self):
        for model in ('Seedance 2.5', 'star-video2.5'):
            with self.subTest(model=model), patch.object(gate, 'cli', return_value={'nodeKey': 'created'}) as remote:
                self.invoke('create', self.task(model=model, resolution='720p'))
                command = remote.call_args.args[0]
                self.assertIn('enableSound=on', command)
                self.assertIn('resolution=720p', command)
                self.assertFalse(any(item.startswith('extendPrompt=') for item in command))
                self.assertNotIn('--run', command)

    def test_seedance25_preflight_rejects_stale_wan_extension(self):
        task = self.task(model='Seedance 2.5', videoNodeId='video')
        responses = self.node_responses(task)
        responses[1]['data']['params']['advancedSettings'] = {}
        with patch.object(gate, 'cli', side_effect=responses):
            gate.preflight(self.root, task)
        responses[1]['data']['params']['advancedSettings']['extendPrompt'] = 0
        with patch.object(gate, 'cli', side_effect=responses):
            with self.assertRaisesRegex(ValueError, 'Unsupported prompt extension'):
                gate.preflight(self.root, task)

    def test_kling_preflight_accepts_schema_settings_and_blocks_extra_fields(self):
        task = self.task(model='可灵 4.0', videoNodeId='video')
        responses = self.node_responses(task)
        del responses[1]['data']['params']['settings']['enableSound']
        responses[1]['data']['params']['advancedSettings'] = {}
        with patch.object(gate, 'cli', side_effect=responses):
            gate.preflight(self.root, task)
        responses[1]['data']['params']['settings']['enableSound'] = 'on'
        with patch.object(gate, 'cli', side_effect=responses):
            with self.assertRaisesRegex(ValueError, 'Node settings'):
                gate.preflight(self.root, task)

    def test_kling45_single_image_frames2video_create_and_preflight(self):
        self.real_check_output = gate.subprocess.check_output
        frames = self.endpoint_task()['frameReferences']
        task = self.task('画幅：9:16\n{{Node start}}',
                         model='Kling 4.5 Preview', modeType='frames2video',
                         resolution='480p', durationSeconds=45,
                         mediaNodeIds=['start'],
                         mediaTypes={'start': 'image'},
                         frameReferences={'start': frames['start']},
                         audioReferences={}, videoNodeId='video')
        task.pop('enableSound', None)
        with patch.object(gate.subprocess, 'check_output', side_effect=self.frame_probe):
            gate.validate_task(self.root, task)
            responses = self.frame_audio_responses(task)
            params = responses[1]['data']['params']
            params['model'] = 'Kling 4.5 Preview'
            params['settings'] = {'duration': 45, 'resolution': '480p'}
            params['advancedSettings'] = {}
            with patch.object(gate, 'cli', side_effect=responses):
                evidence = gate.preflight(self.root, task)
            self.assertEqual(evidence['settings'], {'resolution': '480p', 'duration': 45})
            self.assertEqual([x['nodeId'] for x in evidence['frameReferences']], ['start'])
            sources = {node['nodeKey']: node for node in responses[3:]}
            def create_response(args):
                return {'nodeKey': 'created-k45'} if 'create' in args else sources[args[1]]
            with patch.object(gate, 'cli', side_effect=create_response) as remote:
                self.invoke('create', {k: v for k, v in task.items() if k != 'videoNodeId'})
            command = next(call.args[0] for call in remote.call_args_list if 'create' in call.args[0])
            settings = [command[i + 1] for i, arg in enumerate(command) if arg == '-s']
            self.assertEqual(settings, [
                'model=Kling 4.5 Preview', 'modeType=frames2video',
                'resolution=480p', 'duration=45', 'count=1',
            ])
            self.assertFalse(any(item.startswith(('ratio=', 'enableSound=', 'extendPrompt=')) for item in settings))
            self.assertNotIn('--run', command)

    def test_kling45_allows_textless_single_image_and_blocks_stale_textlist(self):
        self.real_check_output = gate.subprocess.check_output
        frames = self.endpoint_task()['frameReferences']
        task = self.task('画幅：9:16\n{{Node start}}',
                         model='Kling 4.5 Preview', modeType='frames2video',
                         resolution='480p', durationSeconds=45,
                         mediaNodeIds=['start'],
                         mediaTypes={'start': 'image'},
                         frameReferences={'start': frames['start']},
                         audioReferences={}, videoNodeId='video')
        task.pop('enableSound', None)
        task.pop('textNodeId', None)
        with patch.object(gate.subprocess, 'check_output', side_effect=self.frame_probe):
            responses = self.frame_audio_responses(task)[1:]  # no text node call
            params = responses[0]['data']['params']
            params['model'] = 'Kling 4.5 Preview'
            params['settings'] = {'duration': 45, 'resolution': '480p'}
            params['advancedSettings'] = {}
            params['textList'] = []
            responses[1]['edges'] = [{'source': 'start', 'target': 'video'}]
            with patch.object(gate, 'cli', side_effect=responses):
                evidence = gate.preflight(self.root, task)
            self.assertEqual(evidence['mediaAndEdges'], 'PASS')
            params['textList'] = [{'nodeId': 'stale-text'}]
            with patch.object(gate, 'cli', side_effect=responses), self.assertRaisesRegex(ValueError, 'Stale textList'):
                gate.preflight(self.root, task)

    def test_project_inputs_cannot_escape_or_be_symlinks(self):
        self.task()
        (self.root / 'linked.md').symlink_to(self.root / 'prompt.md')
        for relative in ['../outside.md', str(self.root / 'prompt.md'), 'linked.md']:
            with self.subTest(relative=relative), self.assertRaises(ValueError):
                gate.project_file(self.root, relative)

    def test_publication_flag_must_be_true_not_truthy_text(self):
        with self.assertRaisesRegex(ValueError, 'Formal index'):
            gate.validate_task(self.root, self.task(localPublicationVerified='pending'))


if __name__ == '__main__':
    unittest.main()
