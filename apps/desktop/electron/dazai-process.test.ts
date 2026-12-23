import { describe, expect, it } from 'vitest'

import { commandLineIsDazaiRuntime } from './dazai-process'

// HX003: process identity comes from a whole argv TOKEN, never an argv substring.
describe('commandLineIsDazaiRuntime (HX003 token matching)', () => {
  it('matches a real Dazai gateway command line', () => {
    expect(commandLineIsDazaiRuntime('dazai\0gateway\0run')).toBe(true)
    expect(commandLineIsDazaiRuntime('dazai gateway run')).toBe(true)
    expect(commandLineIsDazaiRuntime('dazai --profile work gateway run')).toBe(true)
  })

  it('matches a Dazai launched by an interpreter (basename of a path token)', () => {
    expect(commandLineIsDazaiRuntime('/venv/bin/python\0/venv/bin/dazai\0gateway\0run')).toBe(true)
    expect(commandLineIsDazaiRuntime('C:\\Dazai\\dazai.exe gateway run')).toBe(true)
  })

  // The bug this replaces: a bare `.includes('dazai')` matched any of these.
  it('does NOT match an unrelated process whose path merely contains "dazai"', () => {
    expect(commandLineIsDazaiRuntime('vim /home/user/dazai-notes.txt')).toBe(false)
    expect(commandLineIsDazaiRuntime('/opt/dazaibrew/bin/tool --run')).toBe(false)
    expect(commandLineIsDazaiRuntime('node /srv/dazai-dashboard/server.js')).toBe(false)
    expect(commandLineIsDazaiRuntime('cat ~/.dazai/config.yaml')).toBe(false)
  })

  // G2 (#150283): the real unmanaged-gateway launch is `python -m dazai_cli.main … gateway
  // run`, which the executable-basename-only matcher REJECTED — so findRunningGatewayProfiles
  // missed a live gateway at first launch / profile repair. Mirror the canonical Python matcher
  // (gateway.status.looks_like_gateway_command_line): recognize the module entry point, by argv
  // TOKENS not a substring, carrying the gateway subcommand.
  it('matches a module-launched gateway (python -m dazai_cli.main … gateway run)', () => {
    expect(commandLineIsDazaiRuntime('python\0-m\0dazai_cli.main\0-p\0x\0gateway\0run')).toBe(true)
    expect(commandLineIsDazaiRuntime('python -m dazai_cli.main -p x gateway run')).toBe(true)
    expect(commandLineIsDazaiRuntime('/venv/bin/python /venv/lib/dazai_cli/main.py gateway run')).toBe(true)
    expect(commandLineIsDazaiRuntime('python -m dazai_cli.main --profile work gateway run')).toBe(true)
  })

  it('does NOT match a module entry without the gateway subcommand, nor an unrelated dazai-tool path', () => {
    // A dazai_cli.main invocation that is not a gateway (e.g. `chat`) is not a running gateway.
    expect(commandLineIsDazaiRuntime('python -m dazai_cli.main chat')).toBe(false)
    // HX003: no substring; an unrelated tool whose path contains "dazai" is never a runtime.
    expect(commandLineIsDazaiRuntime('/opt/dazai-tool/foo gateway run')).toBe(false)
    // `-p gateway` is a profile value, not a subcommand.
    expect(commandLineIsDazaiRuntime('python -m dazai_cli.main -p gateway chat')).toBe(false)
  })
})
