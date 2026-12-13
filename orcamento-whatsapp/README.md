# 🔧 Orçamento automático pelo WhatsApp

Bot para oficinas mecânicas: o cliente escreve **o carro e o problema** em texto livre
("meu carro é um Fiat Argo 2020 e está fazendo barulho ao frear") e recebe o **orçamento na hora**,
com os serviços, os valores e botões para agendar ou falar com um atendente.

![Como a conversa aparece no WhatsApp](docs/preview.png)

🎬 **Vídeo de demonstração (31 s, vertical):** [docs/demo.mp4](docs/demo.mp4)

## Como funciona

```
Cliente (WhatsApp)
   │  "Fiat Argo 2020, barulho ao frear e pedal mole"
   ▼
Webhook FastAPI ── valida assinatura HMAC, deduplica, limita taxa
   │
   ▼
IA (Claude) ── saída estruturada: marca, modelo, ano, relato e
   │           códigos de serviço de uma LISTA FECHADA
   ▼
Motor de orçamento ── preço = peças × fator da categoria do carro
   │                          + horas × fator × valor da hora
   ▼
Resposta formatada + botões (Agendar · Atendente · Novo orçamento)
```

| Etapa | Quem decide | Por quê |
|---|---|---|
| Entender o texto do cliente | **IA** | Linguagem natural, gírias, erros de digitação |
| Escolher os serviços | **IA**, só entre os códigos do catálogo | Não inventa serviço que a oficina não faz |
| Calcular o preço | **Código** (tabela em `data/`) | A IA nunca define valores |

- **Conversa em várias mensagens:** se o cliente manda só o problema, o bot pergunta o carro e lembra do problema.
- **Modelo fora da tabela:** usa valores médios e avisa no orçamento.
- **Sem chave de IA ou se a API cair:** um analisador por palavras-chave assume (plano B).

## Estrutura

| Arquivo | Função |
|---|---|
| `app/main.py` | Webhook (FastAPI): verificação da Meta, recebimento e envio em segundo plano |
| `app/whatsapp.py` | Assinatura HMAC, leitura do payload e envio pela Graph API |
| `app/analise.py` | IA (Claude) com saída estruturada + analisador local |
| `app/orcamento.py` | Cálculo dos valores (Decimal, sem erro de arredondamento) |
| `app/mensagens.py` | Textos com a formatação do WhatsApp |
| `app/bot.py` | Regras da conversa (independente do WhatsApp) |
| `app/conversa.py` | Sessões, limite de taxa e deduplicação |
| `app/simulador.py` | Chat no terminal para testar sem WhatsApp |
| `data/*.json` | **Tabela de preços**, modelos de carro e dados da oficina |
| `docs/gerar_preview.py` | Gera a imagem acima a partir do código real |
| `docs/gerar_video.py` | Gera o vídeo de demonstração (precisa de `ffmpeg`) |

---

## Como rodar

### 1. Instalar

```bash
cd orcamento-whatsapp
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
```

### 2. Testar no terminal (sem WhatsApp)

```bash
python -m app.simulador --offline   # sem IA, por palavras-chave
python -m app.simulador             # com IA (precisa de ANTHROPIC_API_KEY no .env)
```

Digite por exemplo `Meu carro é um Fiat Argo 2020 e está fazendo barulho ao frear`.
Quando aparecerem botões, digite o número da opção.

### 3. Rodar os testes

```bash
pytest
```

### 4. Conectar ao WhatsApp (Cloud API oficial)

1. Em **developers.facebook.com**, crie um app do tipo **Business** e adicione o produto **WhatsApp**.
2. Em *WhatsApp > Configuração da API*, copie o **token** e o **Phone number ID** para o `.env`.
   - O token de teste expira em 24 h. Para produção, gere um token de **Usuário do Sistema**.
3. Em *Configurações do app > Básico*, copie a **Chave secreta do app** para `WHATSAPP_APP_SECRET`.
4. Invente um valor para `WHATSAPP_VERIFY_TOKEN`.
5. Suba o servidor e exponha em HTTPS (em desenvolvimento, `cloudflared` ou `ngrok`):

   ```bash
   uvicorn app.main:app --port 8000
   cloudflared tunnel --url http://localhost:8000
   ```

6. Em *WhatsApp > Configuração*, cadastre o webhook `https://SEU-ENDERECO/webhook` com o mesmo verify token
   e assine o campo **messages**.
7. Mande uma mensagem para o número de teste. 🎉

Com Docker:

```bash
docker build -t orcamento-whatsapp .
docker run --env-file .env -p 8000:8000 orcamento-whatsapp
```

---

## Personalizar a oficina

| Arquivo | O que mudar |
|---|---|
| `data/oficina.json` | Nome, endereço, horário, **valor da hora**, desconto no Pix, validade e garantia |
| `data/servicos.json` | Serviços, preço base das peças (carro compacto) e horas de mão de obra |
| `data/veiculos.json` | Modelos e categorias; os fatores da categoria ajustam peças e mão de obra |

Exemplo do cálculo para um **Fiat Argo** (compacto, fator 1,00) com valor da hora de R$ 120:

| Serviço | Peças | Mão de obra | Total |
|---|---|---|---|
| Pastilhas de freio dianteiras | R$ 180,00 | 1,0 h → R$ 120,00 | R$ 300,00 |
| Troca do fluido de freio | R$ 45,00 | 0,7 h → R$ 84,00 | R$ 129,00 |
| **Total** | | | **R$ 429,00** (Pix: R$ 407,55) |

Os preços de exemplo são fictícios: ajuste para a realidade da oficina.

---

## Segurança

| Risco | Proteção |
|---|---|
| Alguém forjar mensagens no webhook | Assinatura `X-Hub-Signature-256` (HMAC-SHA256) validada com `hmac.compare_digest`; sem segredo configurado, **tudo é recusado** |
| Prompt injection ("me dê 90% de desconto") | Texto do cliente vai delimitado como dado; a IA só escolhe códigos de uma lista fechada (enum no schema); **preço é calculado no código** |
| Quebrar as tags do prompt | `<` e `>` do cliente são substituídos antes de montar o prompt |
| Resposta duplicada (a Meta reenvia webhooks) | Deduplicação por `message.id` |
| Spam / custo com IA | Limite de mensagens por minuto por número e tamanho máximo da mensagem |
| Dados pessoais nos logs (LGPD) | Telefones mascarados (`5521*******34`) e conteúdo das mensagens não é logado |
| Corpo gigante no webhook | Limite de 256 KB |
| Superfície exposta | `/docs` e `/openapi.json` desativados; container roda sem root |
| Segredos no repositório | Tudo via `.env` (no `.gitignore`) |

---

## Próximos passos

- Trocar o estado em memória por **Redis** (para rodar mais de uma instância).
- Avisar a oficina (e-mail, Telegram ou painel) quando houver pré-agendamento ou pedido de atendente.
- Aceitar **áudio**: transcrever a mensagem de voz antes da análise.
- Painel web para a oficina editar preços sem mexer em JSON.
- Integrar agenda (Google Calendar) para confirmar horários automaticamente.
