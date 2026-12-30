import { Plugin } from "@opencode/plugin"
import { appendFile, readFile, writeFile } from "node:fs/promises"
import path from "node:path"

// matiamobility: düzeltilen hatanın deterministik kaydı.
// Kullanım: önce hatayı DÜZELT, kök nedeni anla, sonra bu tool'u çağır.
// Secret (şifre, API key, SSH key içeriği) argümanlara ASLA yazma.
// V2 portu: V1 `tool()` helper'ı -> `ctx.tool.transform(editor => editor.add(...))`.
// Kayıt: yalnızca .agents/memory/errors-log.md (Mem0 kaldırıldı; kalıcı hafıza Magic Context'te).

/** Fingerprint'i (buyuk/kucuk harf duyarsiz) iceren [auto] satirlarini siler; diger satirlari ve son-newline durumunu korur. */
export function pruneAutoLines(content: string, fingerprint: string): string {
  if (!fingerprint) return content
  const needle = fingerprint.toLowerCase()
  return content
    .split("\n")
    .filter((l) => {
      const seg = l.toLowerCase().split("|")[1] ?? ""
      return !(seg.includes("[auto]") && seg.includes(needle))
    })
    .join("\n")
}

/** Fingerprint, [auto] ICERMEYEN (kurate) bir satirda geciyor mu? [auto]-only eslesme curated sayilmaz. */
export function hasCuratedLine(content: string, fingerprint: string): boolean {
  if (!fingerprint) return false
  return content.split("\n").some((l) => !l.includes("[auto]") && l.includes(fingerprint))
}

export default Plugin.define({
  id: "log-error",
  async setup(ctx) {
    const directory = ctx.location.directory

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "log_error",
        description:
          "Duzeltilen bir dev hatasini .agents/memory/errors-log.md dosyasina tek satir olarak kaydet. Once hatayi duzeltip kok nedeni bul, sonra cagir.",
        input: {
          type: "object",
          properties: {
            fingerprint: {
              type: "string",
              description:
                "Kisa parmak izi: arac + semptom, ornek: 'powershell ps1 parse Missing closing } (em-dash satirlari)'. [auto] satırındaki hata özetiyle aynı anahtar kelimeyi kullan; log_error eşleşen [auto] satırını otomatik siler.",
            },
            cause: {
              type: "string",
              description: "Kok neden, tek cumle, ornek: 'BOMsuz UTF-8 + em-dash ANSI okununca U+201D olur'",
            },
            fix: {
              type: "string",
              description: "Cozum, tek cumle, ornek: 'BOM ekle + dashleri ASCII yap'",
            },
          },
          required: ["fingerprint", "cause", "fix"],
          additionalProperties: false,
        },
        async execute(input) {
          const args = input as { fingerprint: string; cause: string; fix: string }
          const date = new Date().toISOString().slice(0, 10)
          const line = `${date} | ${args.fingerprint} | ${args.cause} -> ${args.fix}\n`
          const file = path.join(directory, ".agents/memory/errors-log.md")

          let fileResult = "atlandi (ayni parmak izi mevcut)"
          try {
            const cur = await readFile(file, "utf8").catch(() => "")
            let updated = cur
            if (!hasCuratedLine(cur, args.fingerprint)) {
              await appendFile(file, line, "utf8")
              fileResult = "eklendi"
              updated = cur + line
            }
            const pruned = pruneAutoLines(updated, args.fingerprint)
            if (pruned !== updated) {
              await writeFile(file, pruned, "utf8")
              fileResult += " (+eslesen [auto] satirlari silindi)"
            }
          } catch (e) {
            fileResult = `hata: ${String(e).slice(0, 120)}`
          }

          return {
            content:
              `errors-log.md: ${fileResult}. ` +
              "Kalıcı ders ise şimdi ctx_memory(action=\"write\", category=PROJECT_RULES|ARCHITECTURE|CONSTRAINTS|CONFIG_VALUES|NAMING, content=\"<fingerprint> | <cause> -> <fix>\") çağır — lint_error_log bunu denetleyemez, dual-write senin sorumluluğun.",
          }
        },
      })
    })
  },
})
