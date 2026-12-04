-- Run as apae_cluster_admin in apae, after checking the restored DDL and ACLs.
BEGIN;

DO $$
DECLARE
    product_schema text;
    runtime_role text;
    relation record;
BEGIN
    IF current_database() <> 'apae' OR current_user <> 'apae_cluster_admin' THEN
        RAISE EXCEPTION 'Execute no destino k3s, no banco apae, com a role administrativa';
    END IF;

    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'apae_migrator') THEN
        CREATE ROLE apae_migrator NOLOGIN NOINHERIT;
    END IF;

    FOREACH product_schema IN ARRAY ARRAY['apae_geral', 'atendimento', 'gestao_escolar', 'site_comemorativo']
    LOOP
        runtime_role := product_schema || '_runtime';
        IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = runtime_role) THEN
            EXECUTE format('CREATE ROLE %I NOLOGIN', runtime_role);
        END IF;
        EXECUTE format('GRANT CONNECT ON DATABASE apae TO %I', runtime_role);
        EXECUTE format('GRANT USAGE ON SCHEMA %I TO %I', product_schema, runtime_role);
        EXECUTE format('GRANT USAGE ON ALL SEQUENCES IN SCHEMA %I TO %I', product_schema, runtime_role);

        FOR relation IN
            SELECT tablename AS name, 'SELECT, INSERT, UPDATE, DELETE' AS privileges
            FROM pg_tables
            WHERE schemaname = product_schema
              AND tablename NOT IN ('flyway_schema_history', '_prisma_migrations')
            UNION ALL
            SELECT viewname, 'SELECT' FROM pg_views WHERE schemaname = product_schema
        LOOP
            EXECUTE format('GRANT %s ON %I.%I TO %I',
                           relation.privileges, product_schema, relation.name, runtime_role);
        END LOOP;
    END LOOP;
END
$$;

REVOKE ALL ON DATABASE apae FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC;
ALTER ROLE apae_admin NOLOGIN;
ALTER ROLE apae_app NOLOGIN;
GRANT CONNECT ON DATABASE apae TO apae_migrator;
GRANT apae_app TO apae_migrator WITH INHERIT FALSE, SET TRUE;

GRANT USAGE ON SCHEMA apae_geral TO atendimento_runtime, gestao_escolar_runtime;
GRANT SELECT ON
    apae_geral.agendamentos, apae_geral.areas_de_atendimento, apae_geral.cadastro_anual_transtorno,
    apae_geral.cadastros_anuais, apae_geral.enderecos, apae_geral.pacientes,
    apae_geral.profissionais_da_saude, apae_geral.responsaveis, apae_geral.transtornos,
    apae_geral.usuarios
    TO atendimento_runtime;

REVOKE EXECUTE ON FUNCTION apae_geral.definir_senha_primeiro_acesso(uuid, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION apae_geral.definir_senha_primeiro_acesso(uuid, text) TO atendimento_runtime;

GRANT SELECT ON apae_geral.pacientes, apae_geral.responsaveis TO gestao_escolar_runtime;
GRANT SELECT, INSERT, UPDATE ON apae_geral.usuarios, apae_geral.enderecos TO gestao_escolar_runtime;

COMMIT;
