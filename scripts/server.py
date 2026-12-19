import argparse, pathlib, subprocess
from mcp.server.fastmcp import FastMCP
from devkit import inspect,test
p=argparse.ArgumentParser(); p.add_argument('--root',required=True); args=p.parse_args(); root=pathlib.Path(args.root).resolve(strict=True)
mcp=FastMCP('gbc-devkit')
def scoped(path):
    result=(root/path).resolve()
    if not result.is_relative_to(root): raise ValueError('Path outside project')
    return result
@mcp.tool()
def inspect_rom(rom:str)->dict:
    """Check ROM header and checksum."""
    return inspect(scoped(rom))
@mcp.tool()
def smoke_test(rom:str,frames:int=600,inputs:str='')->dict:
    """Run deterministic emulator input and save screenshots under artifacts."""
    return test(scoped(rom),frames,scoped('artifacts'),inputs)
@mcp.tool()
def build_project()->dict:
    """Run make in the trusted project root. Requires installed GBDK and make."""
    r=subprocess.run(['make'],cwd=root,capture_output=True,text=True,timeout=120)
    return {'returncode':r.returncode,'stdout':r.stdout[-12000:],'stderr':r.stderr[-12000:]}
if __name__=='__main__': mcp.run(transport='stdio')
