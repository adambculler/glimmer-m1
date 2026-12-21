"""Run the standard rc7 CLI with a prompt-free per-turn counter sink for streams."""
import logging
import math
import sys


def emit_metrics(record, output):
    # rc7 serving_chat._log_generation_stats emits this format before the finish chunk.
    # Never call getMessage(), print exception text or retain any arbitrary log fields.
    if not isinstance(record.msg,str) or not record.msg.startswith('llm_turn_stats session_id='):
        return
    if not isinstance(record.args,tuple) or len(record.args)<12:
        return
    values=record.args[2:10]
    if not all(type(v) in (int,float) and 0<=v<1e12 and math.isfinite(v) for v in values):
        return
    if not all(type(v) is int for v in values[:4]):
        return
    fields=('prompt_tokens','reused_prompt_tokens','prefilled_prompt_tokens','completion_tokens',
            'prefill_ms','prefill_tok_s','decode_ms','decode_tok_s')
    print('llm_turn_stats numeric',*(f'{key}={v}' for key,v in zip(fields,values)),file=output,flush=True)


class Numeric(logging.Handler):
    def emit(self,record):
        emit_metrics(record,sys.stderr)


if __name__=='__main__':
    from muse_inference.cli import main
    channel=logging.getLogger('muse_inference._vendor.llm_server.serving_chat')
    channel.addHandler(Numeric())
    channel.setLevel(logging.INFO)
    channel.propagate=False
    sys.exit(main())
