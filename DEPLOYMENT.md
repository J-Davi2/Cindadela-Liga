# Publicação gratuita no Vercel

O app usa o Vercel para executar o Flask e o Supabase para persistir o banco
PostgreSQL e as imagens. Os planos gratuitos têm limites e podem ser pausados
ou alterados pelos provedores.

## Preparação

1. Crie um projeto Supabase no plano gratuito.
2. Crie dois buckets públicos no Storage, com estes nomes exatos:
   - `profiles`
   - `events`
3. Copie a URL do projeto, a chave de serviço secreta e a URL de conexão
   PostgreSQL com SSL (prefira a conexão pooler/transacional para o Vercel).
4. Importe este repositório no Vercel e adicione estas variáveis de ambiente
   nos ambientes Vercel que serão usados (Production e, se necessário, Preview):
   - `SECRET_KEY`: valor aleatório exclusivo do app, com pelo menos 32 caracteres.
   - `DATABASE_URL`: URL PostgreSQL do Supabase.
   - `SUPABASE_URL`: URL do projeto Supabase.
   - `SUPABASE_SERVICE_ROLE_KEY`: chave de serviço secreta do Supabase.
   - `CRON_SECRET`: segredo aleatório com pelo menos 16 caracteres para proteger o agendador.
5. Faça o deploy. O app cria/atualiza as tabelas ao iniciar.

Não publique valores secretos no GitHub. `.env.example` contém apenas os nomes
das variáveis; mantenha o arquivo real `.env` fora do repositório.

## Dados locais existentes

O banco SQLite e as imagens locais não são enviados pelo Git (estão no
`.gitignore`). Para preservar dados já cadastrados, execute
`python -m scripts.migrate_local_data` uma única vez **antes** de usar o app
publicado. A migração leva contas, eventos, avisos, enquetes, votos e o banco
de desafios (não leva sorteios locais nem pontuação de teste). Ela precisa de
`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` e dos buckets
criados.

Para criar a primeira conta mestre no banco remoto, configure `DATABASE_URL`
no terminal local e execute `python -m app.main create-master`.

## Execução local

Sem variáveis do Supabase, o app continua usando SQLite e imagens locais. Com
as variáveis configuradas, usa o mesmo banco e Storage remotos do deploy.

## Sistema de desafios

O agendador do Sistema roda às quartas e aos sábados às 05:00 UTC (02:00 em
Brasília). Ele prepara uma rodada equilibrada para a semana e define horários
aleatórios de revelação entre 08:00 e antes de 12:00, no fuso de São Paulo.
Os participantes têm até 23:59 do dia sorteado. O site consulta as missões
quando os membros estão conectados; nesta etapa não há envio de e-mail.

O Sistema começa desativado. Um administrador deve cadastrar desafios no
painel e ativá-lo quando o grupo estiver pronto. No Vercel, configure
`CRON_SECRET` nas variáveis de ambiente e faça um novo deploy para proteger o
agendamento. A execução agendada do Vercel pode ter variação de até 59 minutos.
No ambiente local, use o botão de sorteio de teste no painel; os testes não
acrescentam pontos ao ranking.
