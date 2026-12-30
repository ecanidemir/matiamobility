import { Plugin } from "@opencode/plugin"
import { appendFile, readFile, stat } from "node:fs/promises"
import path from "node:path"

// Odoo Hub: oturum hatalarını otomatik ham log'a düşürür.
// Kürasyon (kök neden + çözüm) hâlâ `log_error` tool'u / `/log-error`
// komutu ile yapılır — bu plugin sadece "hiçbir hata kaybolmasın" garantisidir.
// V2 portu: V1 `event` hook'u -> `ctx.event.subscribe()` + cleanup'ta abort.
//
// Prototip genişletmeler (2026-12-30):
//  1) tool.execute.after error -> [auto] tool-error satırı (sessiz araç hataları)
//  2) context hook: bugünkü kürate edilmemiş [auto] satırı varsa tek satırlık
//     sistem hatırlatması enjekte eder (kürate edilince kendiliğinden söner).
// Her iki hook da ayrı try/catch içinde kayıt edilir: biri bu build'de
// yoksa baz yakalama (session.error) yine de çalışır.

const LOG_REL = ".agents/memory/errors-log.md"
const MAX_AUTO_LINES = 200

function redact(s: string): string {
  return s
    .replace(/[A-Za-z0-9_]*?(API[_-]?KEY|PASSWORD|TOKEN|SECRET)[A-Za-z0-9_]*?\s*[:=]\s*\S+/gi, "$1=[REDACTED]")
    .replace(/Bearer\s+\S+/gi, "Bearer [REDACTED]")
    .replace(/\b(sk|m0|ghp|gho|glpat)_[A-Za-z0-9_-]+/g, "[REDACTED]")
}

function summarize(event: any): string {
  // session.error olayinin FAYDALI kismini cikar: hata adi + mesaji.
  // (Eski kod JSON'un ilk 160 karakterini aliyordu; orada sadece evt_/ses_
  // ID'leri oldugu icin mesaj alani hic yazilmiyor, kursunamaz satirlar
  // uretiliyordu. Bkz: errors-log.md 2026-10-02 temizligi.)
  const props = event?.properties ?? {}
  const err = props.error ?? {}
  const name = err.name ?? event?.type ?? "session.error"
  const data = err.data ?? {}
  const rawMsg = err.message ?? data.message ?? data.error ?? data.statusText ?? ""
  const code = data.statusCode ?? data.status ?? data.code ?? err.code ?? ""
  const head = code ? `${name} [${code}]` : `${name}`
  const body = typeof rawMsg === "string" ? rawMsg : JSON.stringify(rawMsg)
  if (!body) return "" // mesaj icerigi yoksa sinyal yok demektir
  return `${head}: ${body}`.replace(/\s+/g, " ").trim()
}

async function appendAuto(directory: string, msg: string): Promise<void> {
  const file = path.join(directory, LOG_REL)
  const cur = await readFile(file, "utf8").catch(() => "")
  const lines = cur.split("\n")
  if (lines.filter((l) => l.includes("[auto]")).length >= MAX_AUTO_LINES) {
    console.warn("[error-logger] auto log cap reached, skipping")
    return
  }
  if (cur.includes(msg)) return // dedup: aynı hata zaten loglanmış
  const date = new Date().toISOString().slice(0, 10)
  await appendFile(file, `${date} | [auto] ${msg} | kürate edilmedi -> /log-error ile işle\n`, "utf8")
}

export default Plugin.define({
  id: "error-logger",
  async setup(ctx) {
    const controller = new AbortController()
    const directory = ctx.location.directory

    void (async () => {
      for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
        if ((event as any)?.type !== "session.error") continue
        try {
          const msg = redact(summarize(event)).slice(0, 160)
          if (!msg) continue // sinyal yoksa olu satir yazma
          await appendAuto(directory, msg)
        } catch (e) {
          console.warn(`[error-logger] skip: ${String(e).slice(0, 120)}`)
        }
      }
    })()

    // 1) Tool hatalarını da ham log'a düşür (sessiz araç hataları).
    //    Shell komutları non-zero exit ile status=completed döner; bu yüzden
    //    shell sonucundaki istisna imzaları (traceback vb.) crash sayılır.
    //    Ham exit-code yakalanmaz (grep exit 1 gibi zararsızlar gürültü olur).
    const CRASH_MARKERS = [
      "Traceback (most recent call last):",
      "FullyQualifiedErrorId",
      "CommandNotFoundException",
      "OperationStopped",
      "panicked at",
      "Segmentation fault",
      "UnhandledPromiseRejection",
      "uncaughtException",
      "ERR_UNHANDLED_REJECTION",
      "Exception in thread",
      "panic:",
    ]
    try {
      await ctx.tool.hook("execute.after", async (event: any) => {
        try {
          const toolName = String(event?.tool ?? event?.id ?? "tool")
          if (event?.status === "error") {
            const raw = event?.error?.message ?? event?.error ?? ""
            const body = typeof raw === "string" ? raw : JSON.stringify(raw)
            if (!body) return
            const msg = redact(`tool-error ${toolName}: ${body}`.replace(/\s+/g, " ").trim()).slice(0, 160)
            if (msg) await appendAuto(directory, msg)
            return
          }
          if (!/shell|bash/i.test(toolName)) return
          let budget = 200000
          const texts: string[] = []
          const walk = (v: any): void => {
            if (budget <= 0) return
            if (typeof v === "string") { texts.push(v.slice(0, budget)); budget -= v.length }
            else if (Array.isArray(v)) v.forEach(walk)
            else if (v && typeof v === "object") Object.values(v).forEach(walk)
          }
          walk(event?.result ?? event?.output ?? event?.content ?? "")
          const blob = texts.join("\n")
          let idx = -1
          for (const m of CRASH_MARKERS) {
            const i = blob.indexOf(m)
            if (i >= 0 && (idx < 0 || i < idx)) idx = i
          }
          if (idx < 0) return
          const sig = blob.slice(idx, idx + 160).replace(/\\n/g, " ").replace(/\s+/g, " ").trim()
          const msg = redact(`tool-error ${toolName}: [crash] ${sig}`).slice(0, 160)
          if (msg) await appendAuto(directory, msg)
        } catch (e) {
          console.warn(`[error-logger] tool hook skip: ${String(e).slice(0, 120)}`)
        }
      })
    } catch (e) {
      console.warn(`[error-logger] tool hook unavailable: ${String(e).slice(0, 120)}`)
    }

    // 2) Bugünkü kürate edilmemiş [auto] satırı varsa tek satırlık hatırlatma.
    let cache: { mtimeMs: number; date: string; count: number } | null = null
    try {
      await ctx.session.hook("context", async (event: any) => {
        try {
          const file = path.join(directory, LOG_REL)
          const st = await stat(file).catch(() => null)
          if (!st) return
          const today = new Date().toISOString().slice(0, 10)
          if (!cache || cache.mtimeMs !== st.mtimeMs || cache.date !== today) {
            const cur = await readFile(file, "utf8").catch(() => "")
            const count = cur.split("\n").filter((l) => l.includes("[auto]") && l.startsWith(today)).length
            cache = { mtimeMs: st.mtimeMs, date: today, count }
          }
          if (cache.count > 0) {
            event.system.push({
              type: "text",
              text: `Hata hafızası hatırlatması: .agents/memory/errors-log.md'de bugün tarihli ${cache.count} kürate edilmemiş [auto] satırı var. Düzelttiğin her hatayı aynı gün /log-error ile kürate et; kalıcı dersi ctx_memory ile yaz.`,
            })
          }
        } catch (e) {
          console.warn(`[error-logger] context hook skip: ${String(e).slice(0, 120)}`)
        }
      })
    } catch (e) {
      console.warn(`[error-logger] context hook unavailable: ${String(e).slice(0, 120)}`)
    }

    return () => controller.abort()
  },
})
