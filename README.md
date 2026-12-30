# Launcher de contas do LoL — Versão 1

[English version](README.en.md)

Programa para Windows que guarda várias contas do League of Legends e, ao clicar em **Jogar**, abre o Riot Client oficial e faz login na conta escolhida.

## Segurança (prioridade do projeto)

- **Nenhuma credencial sai do seu PC:** o launcher não faz nenhuma requisição de rede, não tem telemetria e só interage com o Riot Client oficial instalado na sua máquina.
- **Sem área de transferência:** a senha é digitada caractere a caractere diretamente nos campos do Riot Client via `SendInput` Unicode — nunca é copiada para o clipboard.
- **Janela validada:** antes de digitar, o programa confirma o título e o processo da janela (`Riot Client.exe` / `RiotClientServices.exe`); se não conferir, aborta.
- **Armazenamento seguro:** senhas ficam apenas no **Gerenciador de Credenciais do Windows** (criptografia DPAPI vinculada ao seu usuário). O arquivo `accounts.json` guarda só apelido e login, nunca senha.
- **Sem rastro:** login e senha não vão para console, log, mensagem de erro nem arquivo de configuração.
- **Trava automática no CI:** o GitHub Actions falha o build se aparecer import de rede/clipboard ou escrita de credencial no código. O Release publica o **SHA-256** do executável para você conferir o download.
- **Código aberto e sem ofuscação:** o `.exe` é gerado diretamente deste repositório público, sem segredos embutidos.

> **Limite honesto:** nenhum programa que digita senha consegue proteger um PC que já tenha malware/keylogger ou outro usuário administrador. Use uma senha exclusiva para o LoL e ative a verificação em duas etapas (Riot Authenticator) na sua conta. Se o 2FA ou captcha aparecer, o launcher para e você conclui direto no cliente oficial — ele nunca tenta burlar verificação.

> **Termos de Uso:** automatizar o login do cliente pode configurar uso de automação de acordo com os Termos de Uso da Riot, com risco de restrição da conta. Use apenas nas suas próprias contas e por conveniência.

## Baixar e usar (sem instalar Python)

1. Baixe `LoLLauncher.exe` na aba **[Releases](../../releases)** (versão mais recente).
2. Confira o hash publicado no Release, se quiser:
   ```powershell
   Get-FileHash .\LoLLauncher.exe -Algorithm SHA256
   ```
3. Execute com duplo clique, cadastre suas contas e clique em **Jogar**.

Após formatar o PC: baixe o `.exe` novamente do Release, cadastre as contas (as senhas salvas ficam ligadas ao perfil antigo do Windows e não são transferidas, por segurança). O programa detecta automaticamente onde o Riot Client foi instalado, mesmo em outro disco. Se precisar, use **Configurações** para informar o caminho manualmente.

## Como funciona

- As contas aparecem em **cards** com apelido, login e selo `senha salva` / `pedir senha`. Clique em um card para selecionar, **duplo clique** (ou o botão **▶** no card) para jogar direto naquela conta.
- Clique em **＋ Nova conta** a qualquer momento para cadastrar outra conta (limpa a seleção e o formulário), informando apelido, login Riot e senha. Para alterar uma conta existente, selecione o card e clique em **Atualizar conta** ou **Cancelar edição** para voltar ao cadastro.
- O campo de senha tem botão **Mostrar / Ocultar**; ao trocar de conta a senha digitada é sempre apagada e ocultada. Atalhos: `Enter` salva o formulário, `Esc` cancela a edição.
- O painel de status mostra as etapas do login com cor e barra de progresso; o rodapé resume a política de segurança.
- Escolha por conta: **Salvar senha criptografada no Windows** ou **pedir a senha toda vez** (nada salvo).
- Clique em **▶ Jogar**: o launcher abre `RiotClientServices.exe`, localiza os campos de login usando o OCR nativo do Windows (PT-BR/EN-US), preenche e confirma. Em seguida, **passa automaticamente pela tela inicial do Riot Client clicando em "Jogar"**, deixando o League of Legends aberto — ele **não** entra em fila automaticamente.
- **Troca automática de conta:** se houver outra conta logada, o launcher fecha o LoL anterior, encerra a sessão no Riot Client (**Encerrar sessão**) e entra na conta selecionada — sem precisar fazer logout na mão.
- **Riot ID automático (primeiro login):** na primeira vez que você entra em uma conta pelo launcher, ele posiciona o mouse sobre o card de nível da conta no LoL, lê `Nome#TAG` pelo OCR nativo e devolve o cursor ao lugar de onde estava. O apelido do card é preenchido com o **Riot ID completo** (ex.: `ZéPeroka#brl`) apenas se estiver vazio ou igual ao login — nunca sobrescreve um apelido escolhido por você. Também guarda `riot_id` e a região deduzida da tag no `accounts.json` (sem senha e **sem nenhuma requisição de rede**), preparados para consultas futuras ao OP.GG. Se o OCR não encontrar a tag, o login termina normalmente e você pode preencher o apelido manualmente.

## Rodar do código-fonte

Requisitos: Windows 10/11, Python 3.10+, League of Legends instalado via Riot Client.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v   # inclui a trava de seguranca
python src\main.py
```

Para gerar o `.exe` localmente:

```powershell
pyinstaller --noconfirm --onefile --noconsole --name LoLLauncher --add-data "src\ocr.ps1;." src\main.py
```

## Estrutura

| Arquivo | Função |
| --- | --- |
| `src/main.py` | Interface gráfica (tkinter) |
| `src/accounts.py` | Índice de contas em `%APPDATA%\LoLLauncher\accounts.json` (sem senhas) |
| `src/credentials.py` | Senhas no Gerenciador de Credenciais do Windows (DPAPI) |
| `src/settings.py` | Detecção portátil do Riot Client (registro + unidades) |
| `src/client.py` | Launch, OCR local, preenchimento e validação da janela |
| `src/ocr.ps1` | Wrapper do `Windows.Media.Ocr` (nativo, offline) |
| `tests/test_security_guard.py` | Bloqueia rede, clipboard e vazamento de credenciais |

## Licença

[MIT](LICENSE)
