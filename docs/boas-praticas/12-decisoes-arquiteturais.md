# 12. Decisões arquiteturais

[← Voltar ao índice](README.md)

Use um Architecture Decision Record (ADR) para registrar escolhas relevantes
sobre infraestrutura, operação ou divisão de responsabilidades. Decisões
pequenas e reversíveis podem ser registradas na issue ou no PR correspondente.

1. Consulte o [índice de ADRs](../adr/README.md) e escolha o próximo número livre.
2. Copie o [template](../adr/template.md) para `docs/adr/NNN-titulo.md`.
3. Registre contexto, alternativas, decisão, motivação, consequências e status.
   Use a data do registro em `AAAA-MM-DD`. Se faltar uma data histórica
   verificável, registre a lacuna.
4. Vincule a evidência da decisão, com data e aprovadores quando registrados.
   A revisão de um documento ou o merge de código têm o alcance indicado na
   fonte. Registre implantação, validação e aceite operacional separadamente.
5. Atualize o [índice de ADRs](../adr/README.md) e a
   [documentação geral](../README.md#decisões-arquiteturais).

Use **Proposto** enquanto a aprovação estiver pendente, **Aceito** quando
houver evidência da decisão e **Substituído** quando outro ADR assumir seu
escopo. Preserve o registro anterior e vincule os dois ADRs nesse caso.

Exemplos que justificam um ADR incluem a escolha de um orquestrador, a
estratégia de GitOps, a divisão dos ambientes, o gerenciamento de
credenciais e a localização dos serviços de observabilidade.
