"""OpenAI streaming meter. Never write generated reasoning or raw request text to disk."""
import hashlib
import re


def repeated(text):
    words = re.findall(r'\w+|[^\s\w]', text)
    shingles = [tuple(words[i:i+8]) for i in range(len(words)-7)]
    return len(shingles)>48 and len(set(shingles)) < len(shingles)*0.5


class Stream:
    def __init__(self, model):
        self.model = model
        self.identified = False
        self.usage = {}
        self.timings = {}
        self.first = self.visible = self.finish = None
        self.answer = ''
        self.reasoning = ''
        self.calls = {}
        self.trace = []
        self.watermark = 0

    def checkpoint(self, now):
        # Liveness only. Never report incomplete windows or character counts as token rates.
        if self.first is None:
            return None
        bucket = int((now-self.first)//30)
        if bucket <= self.watermark:
            return None
        self.watermark = bucket
        count = self.timings.get('predicted_n')
        return dict(seconds=round(now,3),predicted=count if type(count) is int and count>0 else None,
                    answer_started=self.visible is not None)

    def add(self, t, obj):
        if 'error' in obj:
            raise ValueError('stream_error')
        if obj.get('model'):
            if obj['model'] != self.model:
                raise ValueError('wrong_model')
            self.identified = True
        if obj.get('timings'):
            self.timings = obj['timings']
            if self.timings.get('predicted_n'):
                self.trace.append((t, self.timings['predicted_n']))
        if obj.get('usage'):
            self.usage = obj['usage']
        for choice in obj.get('choices', []):
            delta = choice.get('delta') or {}
            text = delta.get('content') or ''
            think = delta.get('reasoning_content') or delta.get('reasoning') or ''
            if (text or think or delta.get('tool_calls')) and self.first is None:
                self.first = t
            if text.strip() and self.visible is None:
                self.visible = t
            self.reasoning += think
            self.answer += text
            if choice.get('finish_reason'):
                self.finish = choice['finish_reason']
            for call in delta.get('tool_calls') or []:
                c = self.calls.setdefault(call['index'], {'id':'', 'type':'function',
                                         'function':{'name':'', 'arguments':''}})
                c['id'] += call.get('id') or ''
                for k in ('name','arguments'):
                    c['function'][k] += (call.get('function') or {}).get(k) or ''

    def recount(self, count):
        # Separate counts omit the hidden channel delimiters and termination token.
        return dict(retoken_answer=count(self.answer) if self.answer else 0,
                    retoken_reason=count(self.reasoning) if self.reasoning else 0)

    def metrics(self, end, done, cache=False):
        pt, ct = (self.usage.get(k) for k in ('prompt_tokens', 'completion_tokens'))
        if not done or not self.identified or self.first is None or end <= self.first or not self.finish:
            raise ValueError('incomplete_stream')
        if type(ct) is not int or type(pt) is not int or pt < 1 or ct < 2:
            raise ValueError('missing_or_insufficient_usage')
        stats = self.timings
        if stats.get('predicted_n', ct) != ct:
            raise ValueError('count_mismatch')
        cached = stats.get('cache_n', (self.usage.get('prompt_tokens_details') or {}).get('cached_tokens'))
        if not cache and cached:
            raise ValueError('cached_prompt')
        text = self.reasoning + '\n' + self.answer
        looping = repeated(text)
        # Report a separate first-30-seconds sample only with actual cumulative token counts.
        window = evidence = None
        if self.trace:
            t0,n0=self.trace[0]
            early=[(t,n) for t,n in self.trace if t<=t0+30]
            if (len(early)>1 and len(self.trace)>len(early) and end>t0+30 and
                    all(a[1]<=b[1] for a,b in zip(self.trace,self.trace[1:]))):
                last,n=early[-1]
                following=self.trace[len(early)][0]
                evidence=dict(first_t=t0,first_count=n0,last_t=last,end_count=n,next_t=following,
                              observations=len(self.trace),points=[[round(t-t0,4),v] for t,v in self.trace if t<=following])
                window = (n-n0)/30
        return dict(model=self.model, prompt_tokens=pt, generated=ct, ttft=self.first,
                    visible=self.visible, elapsed=end, tps=(ct-1)/(end-self.first),
                    end_to_end=ct/end, prefill=pt/self.first if not cached and self.first else None,
                    finish=self.finish, cached=cached, server_tps=stats.get('predicted_per_second'),
                    prompt_tps=stats.get('prompt_per_second'), drafted=stats.get('draft_n',0),
                    accepted=stats.get('draft_n_accepted',0), looping=looping, tps30=window, window=evidence,
                    answer_repetition=repeated(self.answer), reason_repetition=repeated(self.reasoning),
                    reason_chars=len(self.reasoning), answer_chars=len(self.answer),
                    answer_sha256=hashlib.sha256(self.answer.encode()).hexdigest())
