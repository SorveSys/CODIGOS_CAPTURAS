
# SorveSys — Microsserviço de Relatórios Preditivos

## Objetivo

Microsserviço desenvolvido em Python para geração e
distribuição de relatórios consolidados de análise
preditiva dos servidores monitorados pelo SorveSys.

## Funcionalidades

- Geração de relatórios consolidados em PDF.
- Visualização gráfica de históricos e previsões.
- Apresentação de indicadores estatísticos.
- Diagnósticos e recomendações técnicas.
- Envio de relatórios por e-mail via SMTP.
- Comunicação com o backend Node.js via API REST.
- Proteção dos endpoints de relatórios por API Key.

## Tecnologias

- Python 3.13
- FastAPI
- Uvicorn
- ReportLab
- Matplotlib
- NumPy
- Pydantic
- Docker
- AWS EC2

## Arquitetura

Dashboard → Node.js → FastAPI → PDF / SMTP

O microsserviço recebe os resultados consolidados
do motor preditivo desenvolvido no backend Node.js,
sem realizar consultas diretamente ao MySQL.

## Métricas contempladas

- Porcentagem de uso da CPU.
- Temperatura da CPU.
- Utilização da memória RAM.
- Utilização do disco.
- Espaço disponível em disco.
- Latência de rede.

## Endpoints

| Método | Endpoint | Finalidade |
|--------|----------|------------|
| GET | /health | Verificar disponibilidade |
| POST | /relatorios/gerar | Gerar relatório PDF |
| POST | /relatorios/enviar | Enviar relatório por e-mail |

Os endpoints POST exigem o cabeçalho X-API-Key.

## Execução local

Configure as variáveis de ambiente utilizando
o arquivo .env.example como referência.

Instale as dependências:

    pip install -r requirements.txt

Inicialize a aplicação:

    python -m uvicorn app:app --host 127.0.0.1 --port 8000

## Execução com Docker

Construção da imagem:

    docker build -t sorvesys-relatorios:1.0 .

Inicialização local do container:

    docker run -d \
      --name sorvesys-relatorios \
      --restart unless-stopped \
      --env-file .env \
      -p 127.0.0.1:8000:8000 \
      sorvesys-relatorios:1.0

## Deploy

O deploy na AWS EC2 será realizado por meio
do script script_nicolas.sh, disponibilizado
no repositório Script_Automacao.

## Segurança

- Credenciais mantidas fora do versionamento.
- API Key utilizada na comunicação entre serviços.
- Container executado com usuário sem privilégios root.
- Acesso à API restrito à infraestrutura autorizada.
- Comunicação SMTP protegida por STARTTLS.

## Projeto

SorveSys — Monitoramento de infraestrutura
de servidores de praças de pedágio.

Projeto acadêmico — SPTech.
