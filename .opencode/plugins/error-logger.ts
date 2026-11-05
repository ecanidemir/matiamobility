import { Plugin } from "@opencode/plugin"
import { appendFile, readFile } from "node:fs/promises"
import path from "node:path"

// Odoo Hub: oturum hatalarını otomatik ham log'a düşürür.
// Kürasyon (kök neden + çözüm + Mem0) hâlâ `log_error` tool'u / `/log-error`
// komutu ile yapılır — bu plugin sadece "hiçbir hata kaybolmasın" garantisidir.
// V2 portu: V1 `event` hook'u -> `ctx.event.subscribe()` + cleanup'ta abort.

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

export default Plugin.define({
  id: "error-logger",
  setup(ctx) {
    const controller = new AbortController()
    const directory = ctx.location.directory

    void (async () => {
      for await (const event of ctx.event.subscribe({ signal: controller.signal })) {
        if ((event as any)?.type !== "session.error") continue
        try {
          const msg = redact(summarize(event)).slice(0, 160)
          // Sinyal yoksa olu satir yazma (mesaj icerigi tasimayan olaylari atla)
          if (!msg) continue
          const file = path.join(directory, LOG_REL)
          const cur = await readFile(file, "utf8").catch(() => "")
          const lines = cur.split("\n")
          if (lines.filter((l) => l.includes("[auto]")).length >= MAX_AUTO_LINES) {
            console.warn("[error-logger] auto log cap reached, skipping")
            continue
          }
          if (cur.includes(msg)) continue // dedup: aynı hata zaten loglanmış
          const date = new Date().toISOString().slice(0, 10)
          await appendFile(file, `${date} | [auto] ${msg} | kürate edilmedi -> /log-error ile işle\n`, "utf8")
        } catch (e) {
          console.warn(`[error-logger] skip: ${String(e).slice(0, 120)}`)
        }
      }
    })()

    return () => controller.abort()
  },
})
