// «صندوق الحماية» — shell-command safety presets and the per-pattern exec
// approval decision. Pure functions (no Electron import) so the presets,
// command classification and approval memory are unit-testable.

import path from 'node:path'

import {
  applyApprovalChoice,
  type DazaiCompanionConfig,
  type DazaiGuardPreset
} from './dazai-companion-config'

export interface DazaiGuardRule {
  clipboard: 'allow' | 'deny' | 'prompt'
  cwdScope: 'anywhere' | 'workspace' | 'workspace-home'
  network: 'allow' | 'deny' | 'prompt'
  timeoutMs: number
}

export const DAZAI_GUARD_PRESETS: Record<DazaiGuardPreset, DazaiGuardRule> = {
  strict: { cwdScope: 'workspace', network: 'deny', clipboard: 'deny', timeoutMs: 15_000 },
  balanced: { cwdScope: 'workspace-home', network: 'prompt', clipboard: 'prompt', timeoutMs: 60_000 },
  open: { cwdScope: 'anywhere', network: 'allow', clipboard: 'allow', timeoutMs: 300_000 }
}

export const DAZAI_GUARD_PRESET_LABELS: Record<DazaiGuardPreset, string> = {
  strict: 'صارم',
  balanced: 'متوازن',
  open: 'مفتوح'
}

export const DAZAI_GUARD_PRESET_DESCRIPTIONS: Record<DazaiGuardPreset, string> = {
  strict: 'يعمل الأمر داخل مجلد المشروع فقط، ويمنع أوامر الشبكة والحافظة، ومهلة قصيرة 15 ثانية.',
  balanced: 'يعمل داخل مجلد المشروع أو مجلد المستخدم، ويطلب موافقة لأوامر الشبكة والحافظة، ومهلة 60 ثانية.',
  open: 'يعمل من أي مجلد، ويسمح بأوامر الشبكة والحافظة، ومهلة 5 دقائق.'
}

export interface DazaiGuardRequest {
  command: string
  cwd?: null | string
  homeDir?: null | string
  platform?: string
  workspaceRoots?: string[]
}

export interface DazaiGuardResult {
  decision: 'allow' | 'deny' | 'prompt'
  matched: 'allow-list' | 'approval' | 'deny-list' | 'preset'
  messageAr: string
  needsApproval: boolean
  pattern: string
  reasons: string[]
  timeoutMs: number
}

const NETWORK_PATTERN = new RegExp(
  [
    '\\b(?:curl|wget|nc|ncat|netcat|telnet|ssh|scp|sftp|ftp)\\b',
    '\\b(?:Invoke-WebRequest|Invoke-RestMethod|iwr|irm|Start-BitsTransfer)\\b',
    '\\b(?:npm|pnpm|yarn|bun)\\s+(?:install|i|add|update|publish)\\b',
    '\\b(?:pip3?|uv\\s+pip)\\s+install\\b',
    '\\bgit\\s+(?:clone|fetch|pull|push|submodule)\\b',
    '\\bdocker\\s+(?:pull|push|login|compose\\s+pull)\\b',
    '\\b(?:apt-get|apt|dnf|apk|brew)\\s+(?:install|update|upgrade)\\b',
    'https?://'
  ].join('|'),
  'i'
)

const CLIPBOARD_PATTERN =
  /\b(?:clip|pbcopy|pbpaste|xclip|xsel|wl-copy|wl-paste|Set-Clipboard|Get-Clipboard|xdotool)\b/i

export function containsNetworkCommand(command: string): boolean {
  return NETWORK_PATTERN.test(command)
}

export function containsClipboardCommand(command: string): boolean {
  return CLIPBOARD_PATTERN.test(command)
}

/**
 * The approval key for a command: the program's basename plus its first
 * non-flag subcommand word ("npm install left-pad" → "npm install"). Stable
 * across arguments so "always" remembers the command, not the exact line.
 */
export function normalizeGuardboxPattern(command: string): string {
  const firstLine = String(command ?? '')
    .trim()
    .split(/\r?\n/)[0]
    .trim()

  if (!firstLine) {
    return ''
  }

  const tokens = firstLine.split(/\s+/).filter(Boolean)
  const rawProgram = (tokens[0] ?? '').replace(/^['"]|['"]$/g, '')
  const program = rawProgram.split(/[\\/]/).pop() || rawProgram
  const rest = tokens.slice(1).filter(token => !token.startsWith('-') && !/^[A-Za-z_]\w*=/.test(token))
  const candidate = (rest[0] ?? '').replace(/^['"]|['"]$/g, '')
  // A subcommand is a plain word ("install", "commit"); a path, URL, file
  // name or number is an argument and stays out of the remembered pattern.
  const subcommand = /^[A-Za-z][A-Za-z0-9_-]*$/.test(candidate) ? candidate : ''
  const pattern = [program, subcommand].filter(Boolean).join(' ')

  return pattern.slice(0, 80)
}

export function isPathWithin(parent: string, child: string, platform = process.platform): boolean {
  if (!parent || !child) {
    return false
  }

  const caseFold = (value: string) => (platform === 'win32' ? value.toLowerCase() : value)
  const normalize = (value: string) => {
    let resolved = path.resolve(value)

    if (platform === 'win32') {
      resolved = resolved.replace(/\//g, '\\')
    }

    return caseFold(resolved)
  }

  const parentNorm = normalize(parent)
  const childNorm = normalize(child)

  if (parentNorm === childNorm) {
    return true
  }

  const relative = path.relative(parentNorm, childNorm)

  return Boolean(relative) && !relative.startsWith('..') && !path.isAbsolute(relative)
}

function isWithinAnyRoot(cwd: string, roots: readonly string[], platform: string): boolean {
  return roots.some(root => Boolean(root) && isPathWithin(root, cwd, platform))
}

function rootsForRequest(config: DazaiCompanionConfig, request: DazaiGuardRequest, scope: DazaiGuardRule['cwdScope']): string[] {
  const roots = [...(request.workspaceRoots ?? []), ...config.guardbox.allowRoots].filter(Boolean)

  if (scope === 'workspace-home') {
    if (request.homeDir) {
      roots.push(request.homeDir)
    }

    const temp = process.env.TEMP || process.env.TMPDIR

    if (temp) {
      roots.push(temp)
    }
  }

  return roots
}

/** Evaluate one shell command against the capability gate, the preset and the approval memory. */
export function evaluateGuardboxRequest(
  config: DazaiCompanionConfig,
  request: DazaiGuardRequest
): DazaiGuardResult {
  const rule = DAZAI_GUARD_PRESETS[config.guardbox.preset] ?? DAZAI_GUARD_PRESETS.balanced
  const platform = request.platform ?? process.platform
  const command = String(request.command ?? '').trim()
  const pattern = normalizeGuardboxPattern(command)
  const reasons: string[] = []
  const base: Pick<DazaiGuardResult, 'matched' | 'pattern' | 'reasons' | 'timeoutMs'> = {
    matched: 'preset',
    pattern,
    reasons,
    timeoutMs: rule.timeoutMs
  }

  if (!config.capabilities.shell) {
    return {
      ...base,
      decision: 'deny',
      needsApproval: false,
      matched: 'preset',
      messageAr: 'صلاحية «أوامر النظام» معطّلة. فعّلها من إعدادات رفيق دزاي ← الصلاحيات.',
      reasons: ['capability-shell-off']
    }
  }

  if (!command) {
    return {
      ...base,
      decision: 'deny',
      needsApproval: false,
      messageAr: 'الأمر فارغ.',
      reasons: ['empty-command']
    }
  }

  if (pattern && config.approvals.deny.includes(pattern)) {
    return {
      ...base,
      decision: 'deny',
      needsApproval: false,
      matched: 'deny-list',
      messageAr: `هذا الأمر مرفوض دائمًا: ${pattern}`,
      reasons: ['deny-list']
    }
  }

  const cwd = request.cwd || ''

  if (rule.cwdScope !== 'anywhere' && cwd) {
    const roots = rootsForRequest(config, request, rule.cwdScope)

    if (roots.length > 0 && !isWithinAnyRoot(cwd, roots, platform)) {
      reasons.push(rule.cwdScope === 'workspace' ? 'cwd-outside-workspace' : 'cwd-outside-workspace-home')

      return {
        ...base,
        decision: 'deny',
        needsApproval: false,
        messageAr:
          rule.cwdScope === 'workspace'
            ? 'صارم: مجلد العمل خارج مجلد المشروع.'
            : 'متوازن: مجلد العمل خارج مجلد المشروع ومجلد المستخدم.',
        reasons
      }
    }
  }

  const network = containsNetworkCommand(command)
  const clipboard = containsClipboardCommand(command)

  if (network) {
    reasons.push('network')

    if (rule.network === 'deny') {
      return {
        ...base,
        decision: 'deny',
        needsApproval: false,
        messageAr: 'صارم: أوامر الشبكة ممنوعة في هذا الوضع.',
        reasons
      }
    }
  }

  if (clipboard) {
    reasons.push('clipboard')

    if (rule.clipboard === 'deny') {
      return {
        ...base,
        decision: 'deny',
        needsApproval: false,
        messageAr: 'صارم: أوامر الحافظة ممنوعة في هذا الوضع.',
        reasons
      }
    }
  }

  if (pattern && config.approvals.allow.includes(pattern)) {
    return {
      ...base,
      decision: 'allow',
      needsApproval: false,
      matched: 'allow-list',
      messageAr: `مسموح دائمًا: ${pattern}`,
      reasons
    }
  }

  return {
    ...base,
    decision: 'prompt',
    needsApproval: true,
    matched: 'approval',
    messageAr: `يتطلب موافقتك قبل التشغيل: ${pattern || command}`,
    reasons
  }
}

/** Apply the user's answer to the approval memory (once / always for this command / deny). */
export function recordApprovalChoice(
  config: DazaiCompanionConfig,
  pattern: string,
  choice: 'always' | 'deny' | 'once'
): DazaiCompanionConfig {
  return applyApprovalChoice(config, pattern, choice)
}
