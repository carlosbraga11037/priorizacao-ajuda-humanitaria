import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import hashlib
import json
import platform
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy
import sklearn
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.impute import KNNImputer, SimpleImputer
from sklearn.metrics import adjusted_rand_score, silhouette_samples, silhouette_score
from sklearn.preprocessing import PowerTransformer, StandardScaler
from threadpoolctl import threadpool_limits


INDICADORES = ["child_mort", "income", "acesso_esgoto_pct", "inflation"]
ROTULOS = ["Mortalidade infantil", "Renda", "Acesso a esgoto (%)", "Inflação (%)"]
PERFIS = {0: "Necessidades mais graves", 1: "Necessidades intermediárias", 2: "Melhores condições relativas"}
CORES = ["#ad493a", "#bf8a36", "#3c7185"]


def limpar(base):
    if not {"country", *INDICADORES}.issubset(base.columns):
        raise ValueError("A base não contém todas as colunas necessárias.")
    if base["country"].isna().any() or base["country"].duplicated().any():
        raise ValueError("Existem países sem identificação ou repetidos.")
    dados = base[INDICADORES].apply(pd.to_numeric, errors="coerce").copy()
    auditoria = []
    for coluna in INDICADORES:
        for i in dados.index:
            valor = dados.at[i, coluna]
            motivo = None
            if pd.isna(valor):
                motivo = "Ausência original" if pd.isna(base.at[i, coluna]) else "Valor não numérico"
            elif not np.isfinite(valor):
                motivo = "Valor não finito"
            elif valor == 99999:
                motivo = "Código suspeito 99999 repetido em diferentes indicadores"
            elif coluna == "child_mort" and valor < 0:
                motivo = "Mortalidade negativa"
            elif coluna == "income" and valor <= 0:
                motivo = "Renda não positiva"
            elif coluna == "acesso_esgoto_pct" and not 0 <= valor <= 100:
                motivo = "Percentual de acesso fora do intervalo de 0 a 100"
            if motivo:
                auditoria.append({"country": base.at[i, "country"], "indicador": coluna,
                                  "valor_original": None if pd.isna(valor) else float(valor), "motivo": motivo})
                dados.at[i, coluna] = np.nan
    if dados.notna().sum().min() < 2:
        raise ValueError("Dados válidos insuficientes em pelo menos um indicador.")
    return dados, pd.DataFrame(auditoria)


def preparar(dados, quantil=0.99, imputacao="mediana", transformar=True, escalonar=True):
    limite = float(dados["inflation"].quantile(quantil)) if quantil is not None else None
    if imputacao == "knn":
        escala_imputacao = StandardScaler().fit(dados)
        temporario = escala_imputacao.transform(dados)
        preenchido = KNNImputer(n_neighbors=5, weights="distance").fit_transform(temporario)
        valores = escala_imputacao.inverse_transform(preenchido)
    else:
        valores = SimpleImputer(strategy="median").fit_transform(dados)
    imputados = pd.DataFrame(valores, index=dados.index, columns=INDICADORES)
    tratados = imputados.copy()
    if limite is not None:
        tratados["inflation"] = tratados["inflation"].clip(upper=limite)
    potencia = None
    if transformar:
        tratados[["child_mort", "income"]] = np.log1p(tratados[["child_mort", "income"]])
        potencia = PowerTransformer(method="yeo-johnson", standardize=False)
        tratados["inflation"] = potencia.fit_transform(tratados[["inflation"]]).ravel()
    escala = StandardScaler().fit(tratados)
    matriz = escala.transform(tratados) if escalonar else tratados.to_numpy()
    parametros = {"limite_inflacao": limite,
                  "medianas_imputacao": {c: float(dados[c].median()) for c in INDICADORES},
                  "lambda_inflacao": None if potencia is None else float(potencia.lambdas_[0]),
                  "media_escala": dict(zip(INDICADORES, escala.mean_.tolist())),
                  "desvio_escala": dict(zip(INDICADORES, escala.scale_.tolist()))}
    return matriz, imputados, tratados, parametros


def agrupar(matriz, k=3, semente=42):
    return KMeans(n_clusters=k, random_state=semente, n_init=50, max_iter=500).fit(matriz)


def nomear(rotulos, imputados):
    valores = imputados.assign(grupo=rotulos).groupby("grupo")["child_mort"].median()
    ordem = valores.sort_values(ascending=False).index
    mapa = {int(original): novo for novo, original in enumerate(ordem)}
    return np.array([mapa[int(r)] for r in rotulos])


def alinhar(referencia, candidato):
    tabela = np.zeros((3, 3), dtype=int)
    for a, b in zip(referencia, candidato):
        tabela[int(a), int(b)] += 1
    linhas, colunas = linear_sum_assignment(-tabela)
    mapa = dict(zip(colunas.tolist(), linhas.tolist()))
    return np.array([mapa[int(r)] for r in candidato])


def salvar_csv(quadro, caminho, index=False):
    quadro.to_csv(caminho, index=index, encoding="utf-8-sig", float_format="%.8g")


def graficos(saida, dados, tratados, metricas, matriz, grupos, zward, paises):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "figure.facecolor": "white", "savefig.facecolor": "white"})
    corr = dados.corr(method="spearman")
    fig, ax = plt.subplots(figsize=(7.1, 4.2))
    im = ax.imshow(corr, vmin=-1, vmax=1, cmap="RdBu")
    nomes = ["Mortalidade", "Renda", "Esgoto", "Inflação"]
    ax.set_xticks(range(4), nomes)
    ax.set_yticks(range(4), nomes)
    for i in range(4):
        for j in range(4):
            v = corr.iloc[i, j]
            ax.text(j, i, f"{v:.2f}".replace(".", ","), ha="center", va="center",
                    color="white" if abs(v) > 0.65 else "black")
    fig.colorbar(im, ax=ax, fraction=0.05, pad=0.04)
    fig.tight_layout()
    fig.savefig(saida / "01_correlacoes.png", dpi=170)
    plt.close(fig)

    fig, eixos = plt.subplots(1, 2, figsize=(9, 3.4))
    for ax, coluna, titulo in zip(eixos, ["inercia", "silhueta"], ["Inércia", "Silhueta média"]):
        ax.plot(metricas.k, metricas[coluna], "o", color="#355e72")
        ax.plot(metricas.k, metricas[coluna], color="#355e72", linewidth=1.4)
        escolhido = metricas.loc[metricas.k == 3].iloc[0]
        ax.scatter([3], [escolhido[coluna]], color=CORES[0], s=70, zorder=3)
        ax.set_xlabel("Número de grupos")
        ax.set_ylabel(titulo)
        ax.set_xticks(metricas.k)
        ax.grid(axis="y", alpha=0.18)
    fig.tight_layout()
    fig.savefig(saida / "02_escolha_k.png", dpi=170)
    plt.close(fig)

    fig, eixos = plt.subplots(2, 2, figsize=(9, 5))
    for i, ax in enumerate(eixos.flat):
        amostras = [dados.loc[grupos == g, INDICADORES[i]].dropna() for g in range(3)]
        caixas = ax.boxplot(amostras, patch_artist=True, tick_labels=["Graves", "Intermediárias", "Melhores"])
        for caixa, cor in zip(caixas["boxes"], CORES):
            caixa.set_facecolor(cor)
            caixa.set_alpha(0.75)
        ax.set_title(ROTULOS[i])
        if i == 1:
            ax.set_yscale("log")
            ax.set_ylabel("Escala logarítmica")
        if i == 3:
            ax.set_yscale("symlog", linthresh=2)
            ax.set_ylabel("Escala simétrica logarítmica")
        ax.grid(axis="y", alpha=0.18)
        ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(saida / "03_perfis.png", dpi=170)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4))
    dendrogram(zward, truncate_mode="lastp", p=25, show_leaf_counts=True, labels=list(paises),
               color_threshold=0, above_threshold_color="#355e72", ax=ax)
    corte = (zward[-3, 2] + zward[-2, 2]) / 2
    ax.axhline(corte, color=CORES[0], linewidth=1)
    ax.text(0.01, corte + 0.4, "Corte em três grupos", transform=ax.get_yaxis_transform(),
            color=CORES[0], fontsize=9)
    ax.set_ylabel("Distância de ligação de Ward")
    ax.set_xlabel("Ramos finais; parênteses indicam o número de países")
    ax.tick_params(axis="x", labelsize=8)
    fig.tight_layout()
    fig.savefig(saida / "04_dendrograma.png", dpi=170)
    plt.close(fig)


def executar(entrada, saida):
    saida.mkdir(parents=True, exist_ok=True)
    base = pd.read_csv(entrada)
    dados, auditoria = limpar(base)
    matriz, imputados, tratados, parametros = preparar(dados)
    if not np.isfinite(matriz).all():
        raise ValueError("A matriz final contém valores inválidos.")
    for i, linha in auditoria.iterrows():
        linha_base = base.index[base.country == linha["country"]][0]
        auditoria.at[i, "valor_imputado"] = imputados.at[linha_base, linha["indicador"]]
    valores_extremos = []
    for c in INDICADORES:
        q1, q3 = dados[c].quantile([0.25, 0.75])
        inferior, superior = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        for i in dados.index[(dados[c] < inferior) | (dados[c] > superior)]:
            valores_extremos.append({"country": base.at[i, "country"], "indicador": c,
                                    "valor": float(dados.at[i, c]), "limite_iqr_inferior": float(inferior),
                                    "limite_iqr_superior": float(superior)})
    metricas = []
    modelos = {}
    for k in range(2, 9):
        modelo = agrupar(matriz, k)
        modelos[k] = modelo
        metricas.append({"k": k, "inercia": float(modelo.inertia_),
                         "silhueta": float(silhouette_score(matriz, modelo.labels_)),
                         "menor_grupo": int(np.bincount(modelo.labels_).min()),
                         "maior_grupo": int(np.bincount(modelo.labels_).max())})
    metricas = pd.DataFrame(metricas)
    grupos = nomear(modelos[3].labels_, imputados)
    grupos_ward = alinhar(grupos, AgglomerativeClustering(n_clusters=3, linkage="ward").fit_predict(matriz))
    zward = linkage(matriz, method="ward", metric="euclidean")
    estabilidade = []
    for semente in [0, 7, 21, 84, 123]:
        comparacao = agrupar(matriz, semente=semente).labels_
        estabilidade.append({"semente": semente, "ari": float(adjusted_rand_score(grupos, comparacao))})

    sensibilidade = []
    rotulos_cenarios = {}
    cenarios = [
        ("Inflação limitada no percentil 95", dados, {"quantil": 0.95}),
        ("Inflação sem limitação", dados, {"quantil": None}),
        ("Imputação por cinco vizinhos", dados, {"imputacao": "knn"}),
        ("Sem transformação de assimetria", dados, {"transformar": False}),
        ("Sem escalonamento final", dados, {"escalonar": False}),
    ]
    sem_turquia = dados.copy()
    sem_turquia.loc[base.country == "Turkey", "inflation"] = np.nan
    cenarios.extend([
        ("Inflação da Turquia tratada como ausente", sem_turquia, {}),
        ("Somente países com quatro valores válidos", dados.dropna(), {}),
    ])
    for nome, subconjunto, opcoes in cenarios:
        z, _, _, _ = preparar(subconjunto, **opcoes)
        rotulos = agrupar(z).labels_
        referencia = grupos[subconjunto.index.to_numpy()]
        alinhados = alinhar(referencia, rotulos)
        sensibilidade.append({"cenario": nome, "paises": len(subconjunto),
                              "ari": float(adjusted_rand_score(referencia, rotulos)),
                              "silhueta": float(silhouette_score(z, rotulos)),
                              "paises_com_grupo_diferente": int((referencia != alinhados).sum())})
        rotulos_cenarios[nome] = dict(zip(base.loc[subconjunto.index, "country"], alinhados.tolist()))

    perfis = imputados.assign(grupo=grupos).groupby("grupo").agg(["median", "mean", "min", "max"])
    perfis.columns = [f"{coluna}_{estatistica}" for coluna, estatistica in perfis.columns]
    perfis.insert(0, "perfil", [PERFIS[g] for g in perfis.index])
    perfis.insert(1, "paises", [int((grupos == g).sum()) for g in perfis.index])
    classificacao = pd.DataFrame({"country": base.country, "grupo": grupos + 1,
                                 "perfil": [PERFIS[g] for g in grupos],
                                 "perfil_ward": [PERFIS[g] for g in grupos_ward],
                                 "concordancia_ward": grupos == grupos_ward,
                                 "silhueta_individual": silhouette_samples(matriz, grupos)})
    classificacao["indicadores_imputados"] = [", ".join(dados.columns[dados.loc[i].isna()]) for i in dados.index]
    for c in INDICADORES:
        classificacao[c] = imputados[c]
    classificacao["inflation_limitada_modelo"] = imputados.inflation.clip(upper=parametros["limite_inflacao"])
    classificacao["inflacao_limitada"] = imputados.inflation > parametros["limite_inflacao"]
    classificacao["prioridade_em_ambos_metodos"] = (grupos == 0) & (grupos_ward == 0)
    classificacao = classificacao.sort_values(["grupo", "country"])
    contingencia = pd.crosstab(pd.Series(grupos + 1, name="KMeans"), pd.Series(grupos_ward + 1, name="Ward"))
    assimetria = pd.DataFrame({"antes": imputados.skew(), "depois": tratados.skew()})

    resumo = {
        "arquivo": entrada.name, "sha256_entrada": hashlib.sha256(entrada.read_bytes()).hexdigest(),
        "paises": int(len(base)), "indicadores_disponiveis": int(len(base.columns) - 1),
        "faltantes_originais_base": int(base.isna().sum().sum()),
        "duplicatas": int(base.duplicated().sum()), "indicadores_modelo": INDICADORES,
        "valores_imputados": int(dados.isna().sum().sum()),
        "paises_com_imputacao": int(dados.isna().any(axis=1).sum()),
        "k_escolhido": 3, "k_maior_silhueta": int(metricas.loc[metricas.silhueta.idxmax(), "k"]),
        "criterio_k": "Três perfis acionáveis; k=2 apresenta maior silhueta, mas separa apenas dois blocos amplos.",
        "parametros": parametros,
        "silhueta_kmeans": float(silhouette_score(matriz, grupos)),
        "silhueta_ward": float(silhouette_score(matriz, grupos_ward)),
        "ari_ward": float(adjusted_rand_score(grupos, grupos_ward)),
        "concordancias_ward": int((grupos == grupos_ward).sum()),
        "prioritarios_em_ambos": int(((grupos == 0) & (grupos_ward == 0)).sum()),
        "tamanhos_ward": {PERFIS[g]: int((grupos_ward == g).sum()) for g in range(3)},
        "prioritarios_kmeans": sorted(base.loc[grupos == 0, "country"].tolist()),
        "prioritarios_apenas_kmeans": sorted(base.loc[(grupos == 0) & (grupos_ward != 0), "country"].tolist()),
        "prioritarios_apenas_ward": sorted(base.loc[(grupos != 0) & (grupos_ward == 0), "country"].tolist()),
        "silhuetas_negativas": int((classificacao.silhueta_individual < 0).sum()),
        "valores_inflacao_limitados": base.loc[imputados.inflation > parametros["limite_inflacao"], "country"].tolist(),
        "sensibilidade": sensibilidade, "estabilidade_sementes": estabilidade,
        "versoes": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__,
                    "scipy": scipy.__version__, "scikit-learn": sklearn.__version__, "matplotlib": matplotlib.__version__}}

    salvar_csv(base.isna().sum().rename("faltantes").to_frame(), saida / "faltantes_base.csv", index=True)
    salvar_csv(auditoria, saida / "auditoria_imputacao.csv")
    salvar_csv(pd.DataFrame(valores_extremos), saida / "outliers_iqr.csv")
    salvar_csv(pd.concat([base[["country"]], dados], axis=1), saida / "indicadores_antes_imputacao.csv")
    salvar_csv(pd.concat([base[["country"]], imputados], axis=1), saida / "indicadores_imputados.csv")
    salvar_csv(pd.concat([base[["country"]], pd.DataFrame(matriz, columns=INDICADORES)], axis=1), saida / "matriz_modelo.csv")
    salvar_csv(metricas, saida / "avaliacao_k.csv")
    salvar_csv(perfis, saida / "perfis.csv", index=True)
    salvar_csv(classificacao, saida / "paises_agrupados.csv")
    salvar_csv(contingencia, saida / "comparacao_ward.csv", index=True)
    salvar_csv(pd.DataFrame(sensibilidade), saida / "sensibilidade.csv")
    salvar_csv(assimetria, saida / "assimetria.csv", index=True)
    salvar_csv(dados.corr(method="spearman"), saida / "correlacao_spearman.csv", index=True)
    salvar_csv(tratados.corr(), saida / "correlacao_apos_transformacao.csv", index=True)
    salvar_csv(pd.DataFrame(rotulos_cenarios).rename_axis("country"), saida / "grupos_sensibilidade.csv", index=True)
    (saida / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    graficos(saida, dados, tratados, metricas, matriz, grupos, zward, base.country)
    print(f"Análise concluída: {len(base)} países, quatro indicadores e três grupos.")
    print(f"Silhueta do KMeans: {resumo['silhueta_kmeans']:.4f}; concordância com Ward: {resumo['ari_ward']:.4f}.")
    print(f"Resultados em: {saida.resolve()}")


def main():
    raiz = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Agrupamento de países para priorizar ajuda humanitária.")
    parser.add_argument("--entrada", type=Path, default=raiz / "paises_help_international.csv")
    parser.add_argument("--saida", type=Path, default=raiz / "resultados")
    args = parser.parse_args()
    with threadpool_limits(limits=1):
        executar(args.entrada, args.saida)


if __name__ == "__main__":
    main()
