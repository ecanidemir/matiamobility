import { Plugin } from "@opencode/plugin"
import { appendFile, readFile } from "node:fs/promises"
import path from "node:path"

// matiamobility: düzeltilen hatanın deterministik çift yazımı.
// Kullanım: önce hatayı DÜZELT, kök nedeni anla, sonra bu tool'u çağır.
// Secret (şifre, API key, SSH key içeriği) argümanlara ASLA yazma.
// V2 portu: V1 `tool()` helper'ı -> `ctx.tool.transform(editor => editor.add(...))`.
// Mem0 user_id `odoo-matiamobility` olarak korundu (klasor adiyla ayni).

export default Plugin.define({
  id: "log-error",
  async setup(ctx) {
    const directory = ctx.location.directory

    await ctx.tool.transform((editor) => {
      editor.add({
        name: "log_error",
        description:
          "Duzeltilen bir dev hatasini kalici hafizaya kaydet: .agents/memory/errors-log.md dosyasina tek satir ekler ve Mem0 bulut hafizasina yazar. Once hatayi duzeltip kok nedeni bul, sonra cagir.",
        input: {
          type: "object",
          properties: {
            fingerprint: {
              type: "string",
              description:
                "Kisa parmak izi: arac + semptom, ornek: 'powershell ps1 parse Missing closing } (em-dash satirlari)'",
            },
            cause: {
              type: "string",
              description: "Kok neden, tek cumle, ornek: 'BOMsuz UTF-8 + em-dash ANSI okununca U+201D olur'",
            },
            fix: {
              type: "string",
              description: "Cozum, tek cumle, ornek: 'BOM ekle + dashleri ASCII yap'",
            },
            scope: {
              type: "string",
              enum: ["project", "global"],
              description: "Mem0 kapsami. Varsayilan project. Arac-genel ders (opencode/PS/git) ise global.",
            },
          },
          required: ["fingerprint", "cause", "fix"],
          additionalProperties: false,
        },
        async execute(input) {
          const args = input as {
            fingerprint: string
            cause: string
            fix: string
            scope?: "project" | "global"
          }
          const date = new Date().toISOString().slice(0, 10)
          const line = `${date} | ${args.fingerprint} | ${args.cause} -> ${args.fix}\n`
          const file = path.join(directory, ".agents/memory/errors-log.md")

          let fileResult = "atlandi (ayni parmak izi mevcut)"
          try {
            const cur = await readFile(file, "utf8").catch(() => "")
            if (!cur.includes(args.fingerprint)) {
              await appendFile(file, line, "utf8")
              fileResult = "eklendi"
            }
          } catch (e) {
            fileResult = `hata: ${String(e).slice(0, 120)}`
          }

          let mem0Result = "atlandi (MEM0_API_KEY yok)"
          const key = process.env.MEM0_API_KEY
          if (key) {
            try {
              const res = await fetch("https://api.mem0.ai/v1/memories/", {
                method: "POST",
                headers: { Authorization: `Token ${key}`, "Content-Type": "application/json" },
                body: JSON.stringify({
                  messages: [{ role: "user", content: line }],
                  user_id: "odoo-matiamobility",
                  metadata: { project: "odoo-matiamobility", source: "opencode-log-error-tool", scope: args.scope ?? "project" },
                }),
              })
              mem0Result = res.ok ? "kaydedildi" : `basarisiz (HTTP ${res.status})`
            } catch {
              mem0Result = "basarisiz (ag hatasi)"
            }
          }

          return { content: `errors-log.md: ${fileResult}; mem0 [${args.scope ?? "project"}]: ${mem0Result}` }
        },
      })
    })
  },
})
