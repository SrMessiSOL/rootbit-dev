"""Reproducible compiler bundle for the static GitHub Pages worker."""
import json
import argparse
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_STORED

root=Path(__file__).resolve().parents[1]
modules='__init__ adaptive client codec compact compiler dev digits37 division evaluation fixture features flow frontend ir language layouts localopt opt paired precision ranges35 profile project ratio registry sbpf schedule solana terminal tlv tuned wide'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path, default=root/'docs/compiler.zip')
with ZipFile(parser.parse_args().output,'w') as bundle:
    for name in modules.split():
        path=f'rb/{name}.py'
        bundle.writestr(ZipInfo(path),(root/path).read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo('finance.root'),(root/'compare/full.root').read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("portfolio.root"),(root/"examples/v24/portfolio.root").read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("portfolio.json"),json.dumps(json.loads((root/"examples/v24/portfolio.json").read_text())[0],indent=2),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("orders.root"),(root/"examples/v27/orders.root").read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("orders.json"),json.dumps(json.loads((root/"examples/v27/orders.json").read_text())[0],indent=2),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("fees.root"),(root/"examples/v25/fees.root").read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("fees.json"),json.dumps(json.loads((root/"examples/v25/fees.json").read_text())[0],indent=2),compress_type=ZIP_STORED)
    case=json.loads((root/'sdk/rent.json').read_text())[0]
    case.pop('expect',None)
    bundle.writestr(ZipInfo('case.json'),json.dumps(case,indent=2),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("quotes.root"),(root/"examples/v34/quotes.root").read_bytes(),compress_type=ZIP_STORED)
    bundle.writestr(ZipInfo("quotes.json"),json.dumps(json.loads((root/"examples/v34/quotes.json").read_text())[0],indent=2),compress_type=ZIP_STORED)
