"""One supervised llama.cpp trial. Does not talk to, pause or unload any existing server."""
from dataclasses import asdict, dataclass
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading
import time

from guard import GIB, active_connections, reject, snapshot
from meter import Stream

MODEL = 'Muse-Glimmer-1.5-30B-INT4'
HOST = '127.0.0.1'
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    drafts: int = 7
    ngram: bool = False
    probabilistic: bool = False
    context: int = 262144
    effort: str = 'medium'
    vision: bool = True
    ubatch: int = 512
    kv: str = 'f16'
    match: int = 24
    span: int = 64
    threads: int = 0

    def command(self, exe, directory, port):
        if not 49152 <= port < 65536 or not 0 <= self.drafts <= 15:
            raise ValueError('bad_port_or_depth')
        if (not 4096 <= self.context <= 262144 or self.effort not in ('low','medium') or
                self.kv not in ('f16', 'q8_0', 'q4_0') or self.ubatch not in (128,256,512,1024,2048)):
            raise ValueError('unreviewed_setting')
        models = Path(directory)
        args = [str(exe), '-m', str(models / (MODEL + '-Q4_K.gguf')), '--alias', MODEL,
                '--host', HOST, '--port', str(port), '--offline', '-np', '1', '-c', str(self.context),
                '-ngl', '999', '-fa', 'on', '--jinja', '-ctk', self.kv, '-ctv', self.kv,
                '-b', '2048', '-ub', str(self.ubatch), '--temp', '1.0', '--top-p', '0.95',
                '--top-k', '64', '--reasoning-format', 'deepseek', '--reasoning-effort', self.effort,
                '--no-webui', '--no-agent', '--no-context-shift', '--slots']
        if self.threads:
            args += ['-t',str(self.threads)]
        if self.vision:
            args += ['--mmproj', str(models / ('mmproj-' + MODEL + '.gguf')), '--image-max-tokens','4096']
        else:
            args += ['--no-mmproj']
        methods = ['ngram-mod'] if self.ngram else []
        if self.ngram:
            args += ['--spec-ngram-mod-n-match',str(self.match),'--spec-ngram-mod-n-max',str(self.span)]
        if self.drafts:
            methods.append('draft-dflash2')
            args += ['--model-draft', str(models / ('dflash-' + MODEL + '-Q4_K.gguf')),
                     '--spec-draft-n-max', str(self.drafts), '-ngld','999']
            if self.probabilistic:
                args += ['--spec-draft-sampling','probabilistic']
        return args + ['--spec-type', ','.join(methods) or 'none']


def port_number():
    for _ in range(20):
        with socket.socket() as s:
            s.bind((HOST,0))
            p = s.getsockname()[1]
            if p >= 49152:
                return p
    raise RuntimeError('no_high_port')


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def backend_identity(directory):
    manifest=directory/'metal-build.json'
    if not manifest.is_file():
        return None
    meta=json.loads(manifest.read_text())
    file=directory/'libggml-metal.1.3.0.dylib'
    code=hashlib.sha256(file.read_bytes()).hexdigest()
    if not (file.resolve().parent==directory.resolve() and meta.get('standalone') is True
            and code==meta.get('sha256') and re.fullmatch('[a-z0-9]{1,16}',meta['variant'])):
        raise ValueError('unexpected_metal_artifact')
    return meta['variant'],code


def progress(obj):
    data=obj.get('prompt_progress')
    if not isinstance(data,dict):
        return None
    subset={k:data.get(k,0) for k in ('processed','total','cache','time_ms')}
    if not all(type(x) in (int,float) and 0<=x<1e10 for x in subset.values()):
        return None
    if not 0<subset['processed']<=subset['total']<=1048576:
        return None
    return subset


def error_classes(text):
    rules={'allocation':r'cannot allocate|out of memory|allocation failed|bad_alloc',
           'context':r'context (?:size|length|window)|max.context|n_ctx.*exceed',
           'draft':r'dflash.{0,50}(?:disable|fail|not support|invalid|unavailable)',
           'invalid_value':r'ValueError:', 'worker':r'worker (?:fail|exit|error)|WorkerError',
           'cli':r'(?:unknown|invalid|unrecognized) (?:argument|option)|no such option',
           'missing':r'No such file|FileNotFoundError|ModuleNotFoundError',
           'device':r'unsupported device|GPU fault|command buffer failed'}
    return sorted(name for name,pattern in rules.items() if re.search(pattern,text,re.I))


def task_hash(payload):
    core={k:v for k,v in payload.items() if k not in ('model','cache_prompt','timings_per_token','reasoning_effort')}
    return digest(json.dumps(core,sort_keys=True,separators=(',',':')))


def valid_tag(tag):
    return bool(re.fullmatch(r'[a-z0-9_-]{1,24}',tag))


def output_dir(root=ROOT):
    # An unpacked kit has an immutable example ledger. Keep new trials separate.
    bundled=(root/'SHA256SUMS').is_file()
    default=root/('local-run' if bundled else 'runs')
    out=Path(os.environ.get('M1_OUT') or default).resolve()
    if bundled and any(out.is_relative_to(root/folder) for folder in ('runs','tables','evidence','data')):
        raise ValueError('choose_a_separate_output_directory')
    if any((out/name).is_symlink() for name in ('ledger.jsonl','configs')):
        raise ValueError('output_link_not_allowed')
    return out


def brief(event,label,data):
    """Small progress receipts for long interactive experiments, never output text."""
    if event in ('start','ready'):
        return f'{label} {event}'
    if event in ('sample','gate'):
        status='pass' if data.get('grade') is True else 'fail'
        return f'{label} {event} {status}'
    if event=='progress':
        return f"{label} input {int(data['processed'])}/{int(data['total'])}"
    if event=='generation_progress':
        value=data.get('predicted')
        count=f' {value} tokens' if type(value) is int else ''
        return f"{label} generation {int(data['seconds'])}s{count}"
    if event=='end':
        summary='ok' if data.get('status')=='ok' else 'interrupted'
        return f'{label} end {summary}'
    return None


class Session:
    def __init__(self, cfg, label):
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,52}',label):
            raise ValueError('bad_label')
        self.cfg, self.label = cfg, label
        self.port = port_number()
        self.process = self.sock = self.lock = None
        self.abort = ''
        self.done = threading.Event()
        self.thread = self.traffic = None
        self.snapshots = []
        self.protected = tuple(int(p) for p in os.environ.get('M1_GUARD_PORTS','').split(',') if p)
        self.out = output_dir()
        self.out.mkdir(parents=True, exist_ok=True)
        self.run = f'{time.time_ns()}-{label}'
        self.model = MODEL
        self.started = time.monotonic()
        self.timeout = int(os.getenv('M1_LIMIT','3600'))
        self.hard_stop = int(os.getenv('M1_STOP_AT','0'))

    def event(self, event, **data):
        record = dict(event=event, run=self.run, label=self.label, at=round(time.time(),3), **data)
        with (self.out/'ledger.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(record, separators=(',',':'), allow_nan=False)+'\n')
        if os.environ.get('M1_BRIEF')=='1':
            note=brief(event,self.label,data)
            if note:
                print(note,flush=True)
        elif event in ('start','ready','sample','gate','end','error'):
            print(event, self.label, {k:round(v,3) if isinstance(v,float) else v for k,v in data.items()
                  if k in ('task','tps','ttft','visible','elapsed','finish','prompt_tokens','generated',
                           'answer_chars','drafted','accepted','grade','startup','why','looping','status','tps30')},flush=True)

    def check(self, extra=0):
        s = snapshot(self.protected)
        self.snapshots.append(s)
        self.event('host', **{'sample':s})
        msg = reject(s,self.snapshots[0],extra)
        if msg:
            raise RuntimeError(msg)
        self.time_check()

    def time_check(self):
        if self.hard_stop and time.time()>=self.hard_stop:
            raise RuntimeError('reserved_window_end')
        if time.monotonic() > self.started+self.timeout:
            raise RuntimeError('budget_expired')

    def interrupt(self, reason):
        self.abort = self.abort or reason
        conn = self.sock
        if conn is not None:
            try:
                conn.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        # Free the test allocation before another model finishes waking. Never target a port or group.
        child = self.process
        if child is not None and child.poll() is None:
            try:
                child.terminate()
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
            except ProcessLookupError:
                pass

    def watch_connections(self):
        while not self.done.is_set() and not self.abort:
            try:
                if active_connections(self.protected):
                    self.interrupt('competing_load')
                    return
            except Exception:
                self.interrupt('traffic_sensor_failure')
                return
            self.done.wait(0.25)

    def watch(self):
        while not self.done.wait(1.5):
            try:
                self.check()
            except Exception as e:
                self.interrupt(str(e) if type(e) is RuntimeError else 'sensor_failure')
                break

    def request(self, path, body=None, timeout=10):
        with_connection = http.client.HTTPConnection(HOST,self.port,timeout=timeout)
        try:
            with_connection.request('GET' if body is None else 'POST',path,
                                    json.dumps(body) if body is not None else None,
                                    {'Content-Type':'application/json'})
            resp = with_connection.getresponse()
            if resp.status != 200:
                raise ValueError(f'http_{resp.status}')
            return json.load(resp)
        finally:
            with_connection.close()

    def command(self):
        return self.cfg.command(Path(os.environ['M1_ENGINE']).resolve(),
                                Path(os.environ['M1_MODELS']).resolve(),self.port)

    def safe_command(self):
        return self.cfg.command('llama-server', 'WEIGHTS', 50000)

    def env(self):
        env = {k:os.environ[k] for k in ('PATH','HOME','TMPDIR','LANG') if k in os.environ}
        env.update(HF_HUB_DISABLE_TELEMETRY='1', HF_HUB_OFFLINE='1', DO_NOT_TRACK='1',
                   NO_PROXY='127.0.0.1,localhost', TRANSFORMERS_OFFLINE='1', OTEL_SDK_DISABLED='true')
        return env

    def __enter__(self):
        self.lock = (Path.home()/'.m1-fieldbench.lock').open('a')
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.event('start', config=asdict(self.cfg), normalized=self.safe_command(), engine=self.runtime_id())
            self.check(27*GIB if self.cfg.context > 131072 else 23*GIB)
            self.thread = threading.Thread(target=self.watch, daemon=True)
            self.thread.start()
            if self.protected:
                self.traffic = threading.Thread(target=self.watch_connections, daemon=True)
                self.traffic.start()
            self.log = tempfile.TemporaryFile(mode='w+b')
            args = self.command()
            self.launch = time.monotonic()
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=self.log,
                                            stderr=subprocess.STDOUT, env=self.env(),start_new_session=True)
            self.ready()
            return self
        except BaseException as e:
            self.__exit__(type(e),e,None)
            raise

    def listening(self):
        check = subprocess.run(['/usr/sbin/lsof','-nP','-a','-p',str(self.process.pid),
                                '-iTCP','-sTCP:LISTEN','-Fn'],timeout=5,text=True,capture_output=True)
        names=[s[1:] for s in check.stdout.splitlines() if s.startswith('n')]
        if names and names != [f'{HOST}:{self.port}']:
            raise RuntimeError('unexpected_bind')
        return bool(names)

    def ready(self):
        bound = False
        while time.monotonic()-self.launch < 180:
            if self.abort:
                raise RuntimeError(self.abort)
            if self.process.poll() is not None:
                raise RuntimeError('startup_exit_'+str(self.process.returncode))
            try:
                bound = bound or self.listening()
                if bound and self.request('/health',timeout=2).get('status') == 'ok':
                    break
            except (OSError,ValueError,http.client.HTTPException):
                pass
            self.done.wait(0.25)
        else:
            raise RuntimeError('health_timeout')
        self.startup = time.monotonic()-self.launch
        ids = [x['id'] for x in self.request('/v1/models')['data']]
        if self.model not in ids:
            raise RuntimeError('missing_model')
        self.verify_server()

    def verify_server(self):
        slots = self.request('/slots')
        if len(slots) != 1 or slots[0].get('n_ctx') != self.cfg.context:
            raise RuntimeError('unexpected_context')
        self.verified_context = slots[0]['n_ctx']
        if getattr(self,'backend',None):
            directory=Path(self.command()[0]).parent
            file=directory/'libggml-metal.1.3.0.dylib'
            mapped=subprocess.check_output(['/usr/sbin/lsof','-nP','-a','-p',str(self.process.pid),
                                             '-d','txt','-Fn'],text=True,timeout=8)
            libs={Path(s[1:]).resolve() for s in mapped.splitlines() if s.startswith('n/')
                  and 'libggml-metal.' in s and s.endswith('.dylib')}
            if libs!={file.resolve()}:
                raise RuntimeError('backend_mapping_mismatch')
            self.event('mapped',variant=self.backend[0],sha256=self.backend[1],unambiguous=True)
        self.check()
        self.event('ready',model=self.model,startup=self.startup,only_loopback=self.listening(),
                   context=self.verified_context, speculative=slots[0].get('speculative'))

    def prepare(self, payload):
        return payload

    def recount(self, meter):
        def count(text):
            return len(self.request('/tokenize', {'content':text, 'add_special':False,
                                                   'parse_special':False})['tokens'])
        return meter.recount(count)

    def runtime_id(self):
        p = subprocess.run([str(self.command()[0]), '--version'], capture_output=True,
                           env=self.env(), text=True, check=True, timeout=20)
        m = re.search(r'build (\d+), commit ([a-f0-9]+)', p.stdout+p.stderr)
        if not m:
            raise RuntimeError('unidentified_runtime')
        self.backend=backend_identity(Path(self.command()[0]).parent)
        suffix=('+'+self.backend[0]+'-'+self.backend[1][:12]) if self.backend else ''
        return 'llama.cpp-b'+m[1]+'-'+m[2]+suffix

    def draft_stats_required(self):
        return bool(self.cfg.drafts)

    def chat(self, messages, limit, seed, cache=False, timed=False, tools=None, **kwargs):
        if self.abort:
            raise RuntimeError(self.abort)
        payload = dict(model=self.model, messages=messages, temperature=1.0, top_k=64, top_p=0.95,
                       stream=True, stream_options={'include_usage':True}, seed=seed,
                       cache_prompt=cache, timings_per_token=timed, reasoning_effort=self.cfg.effort)
        if limit:
            payload['max_tokens'] = limit
        if tools:
            payload['tools'] = tools
        payload.update(kwargs)
        body = json.dumps(self.prepare(payload), separators=(',',':'))
        conn = http.client.HTTPConnection(HOST,self.port,timeout=self.timeout)
        meter = Stream(self.model)
        finished = False
        first_sample = len(self.snapshots)
        mark = -1
        try:
            start = time.perf_counter()
            conn.request('POST','/v1/chat/completions',body,{'Content-Type':'application/json'})
            self.sock = conn.sock
            resp = conn.getresponse()
            if resp.status != 200:
                raise ValueError(f'completion_http_{resp.status}')
            for line in resp:
                now = time.perf_counter()-start
                if self.abort:
                    raise RuntimeError(self.abort)
                if not line.startswith(b'data:'):
                    continue
                data = line[5:].strip()
                if data == b'[DONE]':
                    finished = True
                    break
                obj=json.loads(data)
                meter.add(now,obj)
                if timed and (pulse:=meter.checkpoint(now)):
                    self.event('generation_progress',**pulse)
                state=progress(obj)
                if state and (state['processed']//4096>mark or state['processed']==state['total']):
                    mark=state['processed']//4096
                    self.event('progress',**state)
            elapsed = time.perf_counter()-start
            if self.abort:
                raise RuntimeError(self.abort)
            metrics = meter.metrics(elapsed,finished,cache)
            metrics.update(input_hash=digest(body), task_hash=task_hash(payload), seed=seed, limit=limit,
                           gpu_load=[s['load'] for s in self.snapshots[first_sample:]])
            metrics.update(self.recount(meter))
            if self.draft_stats_required() and metrics['generated']>=32 and not metrics['drafted']:
                raise ValueError('no_draft_activity')
            return metrics, meter.answer, list(meter.calls.values())
        finally:
            self.sock = None
            conn.close()

    def drain(self):
        until = time.monotonic()+90
        while self.process.poll() is None and time.monotonic()<until:
            try:
                slots = self.request('/slots',timeout=3)
                if all(not s.get('is_processing',True) for s in slots):
                    return
            except (OSError,ValueError,http.client.HTTPException):
                pass
            self.done.wait(0.3)
            if self.done.is_set():
                threading.Event().wait(0.3)

    def __exit__(self, typ, error, tb):
        try:
            self.done.set()
            for thread in (self.thread,self.traffic):
                if thread:
                    thread.join(timeout=10)
            why = self.abort or (str(error) if typ in (ValueError, RuntimeError) and
                                 re.fullmatch('[a-z0-9_-]{1,64}',str(error)) else typ.__name__ if typ else '')
            if self.process is not None:
                if self.process.poll() is None:
                    if error and hasattr(self,'startup'):
                        self.drain()
                    self.process.terminate()
                    self.process.wait(timeout=120)
                if self.process.returncode not in (0,-15):
                    why = why or 'server_exit_'+str(self.process.returncode)
                if self.listening():
                    raise RuntimeError('test_listener_still_active')
            if hasattr(self,'log'):
                self.log.seek(0)
                logs = self.log.read().decode('utf-8','replace')
                lines=[line.strip() for line in logs.splitlines() if re.search(
                    r'build =|offloaded \d+/|n_ctx_per_seq\s+=|draft acceptance|mean acceptance|KV buffer size|Metal.*buffer size|acceptance rate|draft acceptance|n_ctx\s+=|using device Metal|^version:|load_tensors:.* buffer size',line)]
                facts=[]
                for line in lines:
                    for pattern in (r'offloaded \d+/\d+ layers',r'n_ctx_per_seq\s+=\s+\d+',
                                    r'KV buffer size\s+=\s+[0-9.]+ MiB',r'using device Metal\d*',
                                    r'Metal\w* (?:model |compute )?buffer size\s+=\s+[0-9.]+ MiB'):
                        match=re.search(pattern,line)
                        if match:
                            facts.append(match.group(0))
                self.event('engine',facts=facts,diagnostics=error_classes(logs))
                self.log.close()
            if self.snapshots:
                try:
                    self.check()
                except Exception as exc:
                    why = why or (str(exc) if type(exc) is RuntimeError else 'sensor_failure')
            self.event('end',status='void' if why else 'ok', why=why, stopped=self.process is None or
                       self.process.poll() is not None)
            if not error and why:
                raise RuntimeError(why)
        finally:
            self.lock.close()
