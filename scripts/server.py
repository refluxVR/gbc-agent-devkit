"""Optional stdio MCP server. Run only against trusted local project directories."""
import argparse, datetime as dt, pathlib, subprocess
from mcp.server.fastmcp import FastMCP
from devkit import inspect, test

parser=argparse.ArgumentParser(); parser.add_argument('--root',required=True); args=parser.parse_args()
root=pathlib.Path(args.root).resolve(strict=True)
mcp=FastMCP('gbc-agent-devkit')

def scoped(path):
    result=(root/path).resolve()
    if not result.is_relative_to(root): raise ValueError('Path outside project')
    return result

@mcp.tool()
def get_project_context()->dict:
    """Read canonical cross-agent project context and current Git status."""
    files={}
    for name in ('AGENTS.md','SKILL.md','PROJECT_STATE.md','HANDOFF.md'):
        p=scoped(name); files[name]=p.read_text() if p.exists() else None
    status=subprocess.run(['git','status','--short'],cwd=root,capture_output=True,text=True)
    log=subprocess.run(['git','log','-5','--oneline'],cwd=root,capture_output=True,text=True)
    return {'files':files,'git_status':status.stdout if status.returncode==0 else 'not a git repository','recent_commits':log.stdout if log.returncode==0 else ''}

@mcp.tool()
def prepare_handoff(agent:str,summary:str)->dict:
    """Append a handoff note; does not commit, push, or publish changes."""
    p=scoped('HANDOFF.md'); state=scoped('PROJECT_STATE.md')
    if not state.exists(): raise ValueError('PROJECT_STATE.md is missing')
    head=subprocess.run(['git','rev-parse','--short','HEAD'],cwd=root,capture_output=True,text=True)
    status=subprocess.run(['git','status','--short'],cwd=root,capture_output=True,text=True)
    stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    block=f'\n## Latest handoff — {stamp}\n\n- Last agent: {agent}\n- Summary: {summary}\n- Git HEAD: {head.stdout.strip() if head.returncode==0 else "not a git repository"}\n- Working tree:\n```text\n{status.stdout.strip() or "clean / not a git repository"}\n```\n- Validation: record only commands actually run in PROJECT_STATE.md.\n'
    p.write_text((p.read_text().rstrip() if p.exists() else '# Agent Handoff')+'\n'+block)
    return {'updated':'HANDOFF.md','git_status':status.stdout}

@mcp.tool()
def inspect_rom(rom:str)->dict:
    """Check ROM header, declared size, CGB flag and checksums."""
    return inspect(scoped(rom))

@mcp.tool()
def smoke_test(rom:str,frames:int=600,inputs:str='')->dict:
    """Run deterministic emulator input and save screenshots under artifacts."""
    return test(scoped(rom),frames,scoped('artifacts'),inputs)

@mcp.tool()
def build_project()->dict:
    """Run make in the trusted project root; this executes project build commands."""
    r=subprocess.run(['make'],cwd=root,capture_output=True,text=True,timeout=120)
    return {'returncode':r.returncode,'stdout':r.stdout[-12000:],'stderr':r.stderr[-12000:]}

if __name__=='__main__': mcp.run(transport='stdio')
