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
4. Importe este repositório no Vercel e adicione estas variáveis de ambiente:
   - `SECRET_KEY`: valor aleatório longo, exclusivo do app.
   - `DATABASE_URL`: URL PostgreSQL do Supabase.
   - `SUPABASE_URL`: URL do projeto Supabase.
   - `SUPABASE_SERVICE_ROLE_KEY`: chave de serviço secreta do Supabase.
   - `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME` e `SMTP_PASSWORD`: credenciais
     SMTP usadas pelo formulário de suporte. O padrão de porta é 587; a porta
     465 também é aceita. Para Gmail, use uma senha de app, não a senha normal.
5. Faça o deploy. O app cria/atualiza as tabelas ao iniciar.

Não publique valores secretos no GitHub. `.env.example` contém apenas os nomes
das variáveis; mantenha o arquivo real `.env` fora do repositório.

## Dados locais existentes

O banco SQLite e as imagens locais não são enviados pelo Git (estão no
`.gitignore`). Para preservar dados já cadastrados, execute
`python -m scripts.migrate_local_data` uma única vez **antes** de usar o app
publicado. A migração precisa das mesmas variáveis acima e dos buckets criados.

Para criar a primeira conta mestre no banco remoto, configure `DATABASE_URL`
no terminal local e execute `python -m app.main create-master`.

## Execução local

Sem variáveis do Supabase, o app continua usando SQLite e imagens locais. Com
as variáveis configuradas, usa o mesmo banco e Storage remotos do deploy.
