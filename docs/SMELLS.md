# Detecção automática de code smells

O pipeline roda `python tools/detectar_smells.py src` a cada push e cria uma issue por ocorrência
(label `code-smell` mais um label do tipo, como `smell-metodo-longo`). Uma issue aberta com o mesmo
título impede a criação de outra igual.

As regras seguem a estratégia da disciplina (INF323, "Estratégias de detecção"): sintomas medidos por
métricas, comparados com limiares e combinados com AND/OR. Os limiares ficam em `tools/smells_limiares.json`;
`regras_ativas` liga e desliga cada regra.

## Regras

| Smell | Estratégia | Limiares padrão |
|---|---|---|
| **God Class** | LOC alto **AND** HS-LCOM alto **AND** FAN-IN alto (slide 152) | LOC ≥ 80, HS-LCOM ≥ 0,8, FAN-IN ≥ 3 |
| **Código Duplicado** | Clones tipo 2: corpos de função com a mesma estrutura, ignorando nomes e literais | ≥ 5 comandos |
| **Variável Global** | Instrução `global`, ou lista/dicionário/conjunto de módulo alterado dentro de funções | — |
| **Objeto Mutável** | `@dataclass` sem `frozen=True` | — |
| **Método Longo** | Linhas de código por função (sem brancos, comentários e docstring) | > 20 linhas |
| **Muitos Parâmetros** | Parâmetros sem contar `self`/`cls` | > 4 |

Definições usadas: LOC conta linhas não vazias, sem comentário puro e sem docstring. HS-LCOM é o LCOM de
Henderson-Sellers (0 = coesão total, 1 = métodos sem atributos em comum), calculado sem o construtor.
FAN-IN é o número de outros módulos que referenciam a classe.

Smells vistos na disciplina que **não** têm regra: Shotgun Surgery (exige histórico do git), Feature Envy,
Obsessão por Tipos Primitivos, Speculative Generality e Comentários (heurísticas com muito falso positivo).
Eles continuam cobertos pelas medidas preventivas de `docs/QUALIDADE.md`.

## Como provocar cada smell (para testes e demonstração)

| Smell | Exemplo mínimo |
|---|---|
| God Class | Classe com ~30 métodos de 3 linhas, cada um usando um atributo próprio (LOC ≥ 80, HS-LCOM = 1), importada por 3 outros módulos |
| Código Duplicado | Duas funções com o mesmo laço e `if` de 5 comandos, mudando só nomes e constantes |
| Variável Global | `cache = {}` no módulo e uma função que faz `cache[k] = v` |
| Objeto Mutável | `@dataclass` sem `frozen=True` |
| Método Longo | Função com 21 linhas de código |
| Muitos Parâmetros | Função com 5 parâmetros |

O primeiro push com o detector novo achou Método Longo e Muitos Parâmetros que já existiam no código
(`criar_app`, `executar`, `_registrar_tentativa`, `Notificacao.nova`) e abriu as issues #33 a #37, fechadas
pelas refatorações correspondentes.

## Executar localmente

```bash
python tools/detectar_smells.py src                       # JSON em stdout, resumo em stderr
python tools/detectar_smells.py src --saida ocorrencias.json
python tools/detectar_smells.py src --limiares meus_limiares.json
pytest tests/unit/test_detector_smells.py
```
