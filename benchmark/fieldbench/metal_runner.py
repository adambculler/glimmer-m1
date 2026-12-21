"""Adapter for the approved first-party Apple Metal vision export, one local session."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess
import threading

from trial import Session, HOST


def turn_counters(text,prompt,generated):
    numeric=r'(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
    pattern=(rf'llm_turn_stats .*?prompt_tokens={prompt} reused_prompt_tokens=0 '
             rf'prefilled_prompt_tokens={prompt} completion_tokens={generated} '
             rf'prefill_ms={numeric} prefill_tok_s={numeric} decode_ms={numeric} decode_tok_s={numeric}(?=\s|$)')
    match=re.search(pattern,text)
    if not match:
        return {}
    a,b,c,d=map(float,match.groups())
    return dict(native_prefill_ms=a,native_prefill_tps=b,native_decode_ms=c,native_decode_tps=d)


@dataclass(frozen=True)
class MetaConfig:
    drafts: int | None = 7
    context: int = 262144
    effort: str = 'medium'
    kv: str = 'default'
    helion_attention: bool = True
    optimized_linears: bool = True

    def command(self, exe, directory, port):
        if not 49152<=port<=65535 or (self.drafts is not None and not 0<=self.drafts<=15):
            raise ValueError('bad_port_or_depth')
        if self.kv not in ('default','q4_gs32_zpf16') or not 4096<=self.context<=262144:
            raise ValueError('unreviewed_setting')
        args=[str(exe),'serve','--model',str(Path(directory)/'model.pte'),
              '--host',HOST,'--port',str(port),'--concurrency','1','--context',str(self.context),
              '--prefix-cache-entries','0','--no-dflash' if self.drafts==0 else '--dflash']
        if self.drafts:
            args += ['--dflash-n-draft',str(self.drafts)]
        if self.kv!='default':
            args += ['--kv-storage',self.kv]
        if not self.helion_attention:
            args += ['--no-helion-attention']
        if not self.optimized_linears:
            args += ['--no-device-optimized-linears']
        return args


class MetalSession(Session):
    def __init__(self, cfg, label):
        super().__init__(cfg,label)
        self.model='glimmer_1_5'

    def command(self):
        py = str(Path(os.environ['M1_ENGINE']).with_name('python'))
        return [py,'-I',str(Path(__file__).resolve().with_name('meta_stats.py')),*super().command()[1:]]

    def safe_command(self):
        return ['python','-I','meta_stats.py',*self.cfg.command('muse-inference','WEIGHTS',50000)[1:]]

    def runtime_id(self):
        py = str(Path(os.environ['M1_ENGINE']).with_name('python'))
        version=subprocess.check_output([py,'-I','-c',
            'from importlib.metadata import version;print(version("muse-inference"))'],text=True,
            env=self.env(),timeout=25).strip()
        if version!='0.1.0rc7':
            raise RuntimeError('unexpected_runtime')
        return 'muse-inference-'+version

    def env(self):
        env=super().env()
        home=self.out/'metal-home'
        home.mkdir(exist_ok=True, mode=0o700)
        env.update(HOME=str(home), HF_HOME=str(home/'hf'), XDG_CACHE_HOME=str(home/'cache'),
                   TOKENIZERS_PARALLELISM='false', PYTHONNOUSERSITE='1')
        return env

    def verify_server(self):
        info=next(i for i in self.request('/v1/models')['data'] if i['id']==self.model)
        self.verified_context=info.get('context_length')
        if self.verified_context!=self.cfg.context:
            raise RuntimeError('unexpected_context')
        self.check()
        self.event('ready',model=self.model,startup=self.startup,only_loopback=self.listening(),
                   context=self.verified_context,speculative=None)

    def prepare(self, payload):
        return {k:v for k,v in payload.items() if k not in ('cache_prompt','timings_per_token')}

    def draft_stats_required(self):
        # OpenAI usage from rc7 does not include the llama.cpp draft counters.
        return False

    def chat(self,*args,**kwargs):
        # The adapter can report per-turn counters separately from OpenAI usage. Never save text.
        start=os.fstat(self.log.fileno()).st_size
        row,answer,calls=super().chat(*args,**kwargs)
        text=os.pread(self.log.fileno(),262144,start).decode('utf-8','replace')
        row.update(turn_counters(text,row['prompt_tokens'],row['generated']))
        return row,answer,calls

    def recount(self, meter):
        from tokenizers import Tokenizer
        import muse_inference
        if not hasattr(self,'tokenizer'):
            path = Path(muse_inference.__file__).parent/'tokenizers/glimmer_1_5/tokenizer.json'
            self.tokenizer=Tokenizer.from_file(str(path))
        data=meter.recount(lambda t:len(self.tokenizer.encode(t,add_special_tokens=False).ids))
        data.update(drafted=None,accepted=None)
        return data

    def drain(self):
        # No /slots API; close our HTTP stream first, then let uvicorn perform graceful shutdown.
        threading.Event().wait(4)
