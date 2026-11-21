"""Disposable Docker + real host worker + Chromium GUI maintenance acceptance."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('maintenance_worker', ROOT / 'scripts/maintenance-worker.py')
host = importlib.util.module_from_spec(spec); spec.loader.exec_module(host)


def main():
    project = 'maintenance-test-' + uuid.uuid4().hex[:8]
    root = ROOT / '.local' / project
    root.mkdir(parents=True)
    (root / 'data').mkdir()
    runtime = root / 'runtime'
    exchange = runtime / 'exchange'
    lc = host.load_lifecycle()
    compose = root / 'compose.json'
    config = {'services': {'preview': {'image':'media-wall-platform:maintenance-test',
        'ports':['127.0.0.1::8080'], 'volumes':[
            {'type':'bind','source':str(root/'data'),'target':'/data'}],
        'read_only':True,'tmpfs':['/tmp'],'restart':'no'}}}
    host.write_json(compose,config)
    good = 'media-wall-platform:' + project + '-good'
    broken = 'media-wall-platform:' + project + '-broken'
    (root / 'Dockerfile').write_text('FROM media-wall-platform:maintenance-test\nLABEL fixture="' + project + '"\n')
    lc.docker('build','-t',good,root)
    (root / 'Dockerfile').write_text('FROM media-wall-platform:maintenance-test\nUSER root\n'
        'RUN printf "from pathlib import Path\\nPath(\"/data/settings.json\").write_text(\"broken migration\")\\nraise SystemExit(1)\\n" > /app/service/app.py\nUSER 10001:10001\n')
    lc.docker('build','-t',broken,root)
    process = None
    try:
        lc.compose(project,compose,'up','-d','--no-build')
        address = lc.compose(project,compose,'port','preview','8080')
        url = 'http://' + address
        config['services']['preview']['ports'] = [address + ':8080']
        host.write_json(compose,config)
        lc.compose(project,compose,'up','-d','--no-build')
        lc.health.check(url,'1.4.0',30)
        subprocess.run([sys.executable,str(ROOT/'scripts/install-maintenance.py'),'--backend','docker',
                        '--directory',str(runtime),'--compose',str(compose),'--project',project,'--url',url],check=True)
        compose=runtime/'compose.json'
        lc.compose(project,compose,'up','-d','--no-build','--pull','never')
        lc.health.check(url,'1.4.0',30)
        config_path=runtime/'config.json'
        worker_config=host.read_json(config_path)
        worker_config['lifecycle_root']=str(root/'lifecycle')
        host.write_json(config_path,worker_config)
        worker=host.Worker(worker_config)
        worker.register('fixture-update',good); worker.register('fixture-broken',broken)
        with (root/'worker.log').open('w') as log:
            process=subprocess.Popen([sys.executable,str(runtime/'scripts/maintenance-worker.py'),'--config',str(config_path),'run'],stdout=log,stderr=subprocess.STDOUT)
            for _ in range(60):
                if (exchange/'status.json').exists(): break
                if process.poll() is not None: raise RuntimeError('Fixture worker exited')
                time.sleep(1)
            subprocess.run(['node', str(ROOT/'scripts/verify-maintenance-browser.cjs')],check=True,
                env={**os.environ,'MAINTENANCE_FIXTURE_URL':url,'MAINTENANCE_FIXTURE_OUTPUT':str(root),'MAINTENANCE_FIXTURE_EXCHANGE':str(exchange)})
        print('PASS: GUI backup, update, restore, failed-update recovery, request isolation and responsive layout.')
        print('Synthetic evidence:',root)
    finally:
        if process:
            process.terminate(); process.wait(timeout=15)
        active = root/'lifecycle'/project/'active.json'
        lc.compose(project,active if active.exists() else compose,'down')
        lc.docker('image','rm',good,broken)


if __name__ == '__main__':
    main()
