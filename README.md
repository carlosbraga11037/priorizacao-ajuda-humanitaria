# Priorização de ajuda humanitária com agrupamento de países

**Mineração de Dados · Ciência de Dados e Inteligência Artificial · PUC-SP · 2026.2**

Uma ONG com um fundo limitado precisa decidir onde concentrar a ajuda. Este projeto agrupa **167 países** por perfil de necessidade, a partir de indicadores socioeconômicos e de saúde, para orientar essa decisão com critério reproduzível em vez de intuição.

> A classificação **não é um ranking**: os países são organizados por perfil e, dentro de cada perfil, em ordem alfabética.

---

## O problema

A base da HELP International (`paises_help_international.csv`) reúne 167 países e 17 indicadores numéricos. A pergunta de negócio é simples de formular e difícil de responder bem: **quais países têm necessidades semelhantes e quais devem receber atenção primeiro?**

## Dados e preparação

| Etapa | O que foi feito |
|---|---|
| Diagnóstico | 167 países, 17 indicadores, 0 duplicatas, 15 valores ausentes na base original |
| Indicadores do modelo | Mortalidade infantil, renda, acesso a esgoto (%) e inflação |
| Auditoria | Cada valor suspeito é registrado com o motivo (ausência, valor não numérico, código `99999` repetido, percentual fora de 0–100, renda não positiva etc.) em `resultados/auditoria_imputacao.csv` |
| Imputação | 6 valores preenchidos em 6 países, pela mediana; a coluna `indicadores_imputados` mostra o que foi preenchido |
| Assimetria | `log1p` em mortalidade infantil e renda; Yeo-Johnson (`PowerTransformer`) na inflação, com limite superior para valores extremos |
| Escala | Padronização (`StandardScaler`) antes do agrupamento |

## Método

- **K-Means** com `k = 3`, semente 42 e 50 inicializações.
- Avaliação de `k` de 2 a 8 por inércia e silhueta. O `k = 2` tem a maior silhueta, mas separa apenas dois blocos amplos; `k = 3` foi escolhido por gerar **três perfis acionáveis** para a ONG.
- **Validação cruzada de método** com agrupamento hierárquico de **Ward**: os dois métodos concordam em 155 dos 167 países (ARI = 0,79).
- **Análise de sensibilidade** em sete cenários (limite da inflação, imputação por vizinhos, sem transformação, sem escala, subconjunto de países completos) e **estabilidade** em cinco sementes adicionais (ARI = 1,0 em todas).

## Resultados

![Perfis dos três grupos: mortalidade infantil, renda, acesso a esgoto e inflação](resultados/03_perfis.png)

| Perfil (K-Means) | Países | Mortalidade infantil (mediana) | Renda (mediana) | Acesso a esgoto (mediana) |
|---|---:|---:|---:|---:|
| Necessidades mais graves | 49 | 88,2 | 1.870 | 26,3% |
| Necessidades intermediárias | 65 | 19,8 | 9.960 | 57,7% |
| Melhores condições relativas | 53 | 5,2 | 32.500 | 85,4% |

- Silhueta: **0,39** (K-Means) e **0,37** (Ward).
- **46 países** aparecem no perfil de maior necessidade **nos dois métodos**. Esses são os candidatos mais robustos à priorização (coluna `prioridade_em_ambos_metodos`).
- Divergências pontuais: Índia, Nepal e Nigéria são prioritários só no K-Means; Vanuatu, só no Ward.
- O que mais muda o resultado é retirar a transformação de assimetria (ARI 0,37 e 64 países trocam de grupo). Por isso a preparação dos dados é a decisão metodológica mais importante do projeto.

<p align="center">
  <img src="resultados/02_escolha_k.png" width="48%" alt="Escolha do número de grupos">
  <img src="resultados/03_perfis.png" width="48%" alt="Perfis dos grupos">
</p>
<p align="center">
  <img src="resultados/01_correlacoes.png" width="48%" alt="Correlações entre indicadores">
  <img src="resultados/04_dendrograma.png" width="48%" alt="Dendrograma de Ward">
</p>

## Estrutura

```
├── paises_help_international.csv   # base original
├── pipeline.py                     # análise completa (limpeza → modelo → validação)
├── gerar_relatorio.py              # gera o relatório em PDF/DOCX a partir dos resultados
├── Relatorio_Ajuda_Humanitaria.pdf # relatório final
├── requirements.txt                # versões exatas usadas
└── resultados/                     # gráficos, classificação dos países, auditorias e sensibilidade
```

## Como executar

```bash
python -m pip install -r requirements.txt
python pipeline.py            # roda a análise e grava em resultados/
python pipeline.py --help     # outras opções de entrada e saída
python gerar_relatorio.py     # regenera o relatório
```

O hash SHA-256 da base de entrada e as versões das bibliotecas ficam registrados em `resultados/resumo.json`, para que qualquer pessoa confira que está reproduzindo a mesma análise.

## O que aprendi

- **Métrica não decide sozinha.** A melhor silhueta (`k = 2`) não era a resposta mais útil para quem vai usar o resultado.
- **A preparação pesa mais que o algoritmo.** A análise de sensibilidade mostrou que transformar a assimetria muda mais o resultado do que trocar K-Means por Ward.
- **Rastreabilidade é parte da entrega.** Auditar cada imputação e registrar versões e hash torna a análise defensável diante de quem toma a decisão.

---

**Carlos Braga** · [LinkedIn](https://www.linkedin.com/in/carlos-braga-724701367)
