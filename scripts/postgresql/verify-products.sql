-- Do not run against the Docker source. Fixtures and writes are rolled back.
BEGIN;

SET LOCAL ROLE apae_geral_runtime;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM apae_geral.pacientes) THEN
        RAISE EXCEPTION 'A amostra de pacientes esperada está vazia';
    END IF;
END
$$;
UPDATE apae_geral.usuarios SET ativo = ativo WHERE id = (SELECT min(id::text)::uuid FROM apae_geral.usuarios);
RESET ROLE;

SET LOCAL ROLE atendimento_runtime;
SELECT count(*) AS profissionais FROM apae_geral.profissionais_da_saude;
INSERT INTO atendimento.tipo_arquivo (id, tipo)
VALUES (9223372036854775807, 'ensaio-postgresql');
DO $$
BEGIN
    IF has_table_privilege(current_user, 'apae_geral.usuarios', 'UPDATE')
       OR NOT has_function_privilege(current_user, 'apae_geral.definir_senha_primeiro_acesso(uuid,text)', 'EXECUTE')
       OR has_schema_privilege(current_user, 'atendimento', 'CREATE') THEN
        RAISE EXCEPTION 'Permissões inesperadas para Atendimento';
    END IF;
END
$$;
RESET ROLE;

SET LOCAL ROLE gestao_escolar_runtime;
SELECT count(*) AS professores FROM gestao_escolar.professores;
UPDATE apae_geral.enderecos SET cidade = cidade WHERE id = (SELECT min(id::text)::uuid FROM apae_geral.enderecos);
DO $$
BEGIN
    IF has_table_privilege(current_user, 'apae_geral.usuarios', 'DELETE')
       OR has_table_privilege(current_user, 'gestao_escolar.flyway_schema_history', 'UPDATE') THEN
        RAISE EXCEPTION 'Permissões inesperadas para Gestão Escolar';
    END IF;
END
$$;
RESET ROLE;

SET LOCAL ROLE site_comemorativo_runtime;
SELECT count(*) AS publicacoes FROM site_comemorativo."TimelinePost";
INSERT INTO site_comemorativo."TimelinePost"
    (id, title, description, "imageUrl", "postDate", "updatedAt")
VALUES ('ensaio-postgresql', 'Ensaio', 'Ensaio', '/ensaio.png', now(), now());
DO $$
BEGIN
    IF has_schema_privilege(current_user, 'apae_geral', 'USAGE')
       OR has_table_privilege(current_user, 'site_comemorativo._prisma_migrations', 'UPDATE') THEN
        RAISE EXCEPTION 'Permissões inesperadas para Site Comemorativo';
    END IF;
END
$$;
RESET ROLE;

SET LOCAL SESSION AUTHORIZATION apae_migrator;
SET LOCAL ROLE apae_app;
CREATE TABLE gestao_escolar.ensaio_migration (id integer);
RESET SESSION AUTHORIZATION;

ROLLBACK;
