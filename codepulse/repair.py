"""At most two experimental model suggestions; observed failures drive retries.

Only explicit approval enables execution, and every run uses unchanged tests in
the attested Docker verifier. No replacement of tests or imported host execution.
"""
import json
import time
from codepulse.local_model import candidate
from codepulse.verification import verify_candidate


def bounded_repair(before, changed, path, tests, instruction, *, approved=False, max_attempts=2, timeout=60, assets=None, control=None, user_id=None):
    if not approved:
        raise ValueError('Explicit approval for bounded isolated candidate verification is required.')
    if not 1<=max_attempts<=2:
        raise ValueError('Repair allows at most two attempts.')
    started=time.monotonic()
    # Establish real baseline/changed outcomes before asking the model. Passing the
    # original as a candidate cannot produce a successful differential correction.
    observed=verify_candidate(before,changed,path,changed[path],tests,approved=True,timeout=timeout,assets=assets)
    report={'experimental':True,'verified':False,'attempts':[], 'initial_verification':observed,
            'reason':'No model correction has passed unchanged regression verification.'}
    if not observed['same_test_inventory'] or not observed['regressions'] or observed['runs']['baseline']['exit_code']!=0:
        report['reason']='A passing baseline and a reproducible regression with identical tests are required before repair.'
        return report
    feedback=json.dumps(observed['runs']['changed'])[-4000:]
    for attempt in range(max_attempts):
        if control:
            control.update('repair',30+attempt*30,f'Experimental suggestion {attempt+1} of {max_attempts}; verification is required')
        record={'attempt':attempt+1,'verified':False}
        try:
            proposed=candidate(changed,path,instruction,feedback=feedback,control=control,user_id=user_id)
            record.update(proposed)
            result=verify_candidate(before,changed,path,proposed['corrected'],tests,approved=True,timeout=timeout,assets=assets)
            record['verification']=result
            record['verified']=result['verified']
            if result['verified']:
                report.update(verified=True,corrected=proposed['corrected'],reason='Selected unchanged tests verified this experimental candidate; broader correctness is not established.')
            else:
                feedback=json.dumps({'previous_diff_candidate':proposed['corrected'][-2500:],
                                     'actual_corrected_run':result['runs']['corrected']})[-5000:]
        except (ValueError,RuntimeError,OSError) as error:
            record['error']=str(error)[:700]
            record['generation']=getattr(error,'generation',None)
            feedback='Previous suggestion rejected: '+str(error)[:1000]+'. Original failure: '+feedback[:2500]
        report['attempts'].append(record)
        if report['verified']:
            break
    report['elapsed_seconds']=round(time.monotonic()-started,3)
    return report
