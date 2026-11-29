from pathlib import Path
import json
import unicodedata
from xml.sax.saxutils import escape

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


RAIZ = Path(__file__).resolve().parent
RESULTADOS = RAIZ / "resultados"
RESUMO = json.loads((RESULTADOS / "resumo.json").read_text(encoding="utf-8"))
METRICAS = pd.read_csv(RESULTADOS / "avaliacao_k.csv")
PERFIS = pd.read_csv(RESULTADOS / "perfis.csv")
ASSIMETRIA = pd.read_csv(RESULTADOS / "assimetria.csv", index_col=0)
CORRELACAO = pd.read_csv(RESULTADOS / "correlacao_spearman.csv", index_col=0)


def numero(valor, casas=1):
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".").replace("-", "−")


def p(texto):
    return ("p", texto)


def h(texto):
    return ("h", texto)


def tabela(linhas, larguras):
    return ("tabela", linhas, larguras)


def figura(nome, largura, altura, legenda):
    return ("figura", nome, largura, altura, legenda)


TRADUCOES = {
    "Afghanistan": "Afeganistão", "Angola": "Angola", "Benin": "Benim",
    "Burkina Faso": "Burkina Faso", "Burundi": "Burundi", "Cambodia": "Camboja",
    "Cameroon": "Camarões", "Central African Republic": "República Centro Africana",
    "Chad": "Chade", "Comoros": "Comores", "Congo, Dem. Rep.": "República Democrática do Congo",
    "Congo, Rep.": "República do Congo", "Cote d'Ivoire": "Costa do Marfim", "Eritrea": "Eritreia",
    "Gambia": "Gâmbia", "Ghana": "Gana", "Guinea": "Guiné", "Guinea-Bissau": "Guiné Bissau",
    "Haiti": "Haiti", "India": "Índia", "Kenya": "Quênia", "Kiribati": "Kiribati",
    "Kyrgyz Republic": "Quirguistão", "Lao": "Laos", "Lesotho": "Lesoto", "Liberia": "Libéria",
    "Madagascar": "Madagascar", "Malawi": "Malawi", "Mali": "Mali", "Mauritania": "Mauritânia",
    "Micronesia, Fed. Sts.": "Micronésia", "Mozambique": "Moçambique", "Myanmar": "Myanmar",
    "Nepal": "Nepal", "Niger": "Níger", "Nigeria": "Nigéria", "Pakistan": "Paquistão",
    "Rwanda": "Ruanda", "Senegal": "Senegal", "Sierra Leone": "Serra Leoa",
    "Solomon Islands": "Ilhas Salomão", "Sudan": "Sudão", "Tajikistan": "Tajiquistão",
    "Tanzania": "Tanzânia", "Timor-Leste": "Timor Leste", "Togo": "Togo", "Uganda": "Uganda",
    "Yemen": "Iêmen", "Zambia": "Zâmbia"
}
NOMES = sorted([TRADUCOES[x] for x in RESUMO["prioritarios_kmeans"]],
               key=lambda x: unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower())

linhas_k = [["Grupos", "Inércia", "Silhueta", "Menor grupo"]]
for _, linha in METRICAS.iterrows():
    linhas_k.append([str(int(linha.k)), numero(linha.inercia, 2), numero(linha.silhueta, 3), str(int(linha.menor_grupo))])

linhas_perfis = [["Indicador", "Necessidades\nmais graves", "Necessidades\nintermediárias", "Melhores condições\nrelativas"],
                 ["Países", *[str(int(v)) for v in PERFIS.paises]]]
for nome, coluna, casas in [("Mortalidade infantil", "child_mort", 1), ("Renda", "income", 0),
                            ("Acesso a esgoto (%)", "acesso_esgoto_pct", 1), ("Inflação (%)", "inflation", 2)]:
    linhas_perfis.append([nome, *[numero(v, casas) for v in PERFIS[f"{coluna}_median"]]])

linhas_assimetria = [["Indicador", "Antes", "Depois"]]
for c, nome in [("child_mort", "Mortalidade infantil"), ("income", "Renda"),
                ("acesso_esgoto_pct", "Acesso a esgoto"), ("inflation", "Inflação")]:
    linhas_assimetria.append([nome, numero(ASSIMETRIA.loc[c, "antes"], 2), numero(ASSIMETRIA.loc[c, "depois"], 2)])

nomes_cenarios = {
    "Inflação limitada no percentil 95": "Limitação da inflação no percentil 95",
    "Inflação sem limitação": "Inflação sem limitação",
    "Imputação por cinco vizinhos": "Preenchimento por cinco vizinhos",
    "Sem transformação de assimetria": "Sem tratamento da assimetria",
    "Sem escalonamento final": "Sem escalonamento final",
    "Inflação da Turquia tratada como ausente": "Inflação da Turquia considerada ausente",
    "Somente países com quatro valores válidos": "Somente os 161 países com dados completos"
}
linhas_sensibilidade = [["Cenário", "ARI", "Mudaram\nde grupo"]]
for s in RESUMO["sensibilidade"]:
    linhas_sensibilidade.append([nomes_cenarios[s["cenario"]], numero(s["ari"], 3), str(s["paises_com_grupo_diferente"])])

paginas = [
    [
        ("titulo", "Priorização de ajuda humanitária"),
        ("subtitulo", "Projeto 1 | Mineração de Dados"),
        h("1 Objetivo e escolha dos indicadores"),
        p("O objetivo deste trabalho é agrupar países com necessidades semelhantes para orientar o uso de um fundo limitado de ajuda humanitária. A proposta é indicar onde a ONG deve concentrar sua atenção e que tipo de apoio faz mais sentido para cada perfil."),
        p("Analisamos 167 países e 17 indicadores numéricos da base fornecida. Não encontramos países repetidos. A base possui 15 valores ausentes, além de registros que precisam de tratamento. O agrupamento foi feito com quatro indicadores, conforme a proposta da atividade."),
        tabela([
            ["Indicador", "Motivo da escolha"],
            ["Mortalidade infantil\nchild_mort", "Representa a gravidade das condições de saúde e ajuda a identificar situações que exigem atenção imediata."],
            ["Renda\nincome", "Indica a capacidade econômica média de enfrentar necessidades básicas sem depender de apoio externo."],
            ["Acesso a esgoto\nacesso_esgoto_pct", "Mostra uma carência de infraestrutura sobre a qual a ONG pode atuar por meio de saneamento e prevenção de doenças."],
            ["Inflação\ninflation", "Acrescenta a pressão dos preços sobre o poder de compra e sobre o custo de manter a ajuda ao longo do tempo."]
        ], [0.30, 0.70]),
        p("Evitamos usar renda e PIB por pessoa ao mesmo tempo, pois representam aspectos econômicos muito próximos. Também deixamos de fora vários indicadores de acesso a serviços, que apresentaram relações muito semelhantes com a renda e a mortalidade. A inflação acrescenta uma dimensão menos repetida entre as variáveis escolhidas."),
        p("Os arquivos não informam o ano de referência nem apresentam um dicionário completo. Por isso, renda e mortalidade são apresentadas na escala da base, sem atribuir uma moeda ou um denominador não documentado. Esgoto é tratado como percentual de acesso e inflação como variação percentual de preços."),
        p("O resultado final separou 49 países com necessidades mais graves, 65 com necessidades intermediárias e 53 com melhores condições relativas. Esses grupos orientam estratégias de atendimento; não estabelecem uma ordem entre os países.")
    ],
    [
        h("2 Limpeza, valores ausentes e extremos"),
        p("Nas quatro variáveis escolhidas havia três ausências originais. Outros três valores foram considerados inválidos ou suspeitos: mortalidade negativa no Chile e o código 99999 na renda de Bangladesh e no acesso a esgoto do Nepal. Esse mesmo código aparece em diferentes colunas da base, inclusive em percentuais que não podem chegar a esse valor. Por isso, adotamos a hipótese de erro de registro e o substituímos por ausência."),
        p("Preenchemos os seis casos com a mediana dos valores válidos de cada indicador. A mediana sofre menos influência dos valores extremos que a média e permite manter todos os países na análise. O preenchimento é uma estimativa, não uma informação observada."),
        tabela([
            ["País", "Indicador", "Problema", "Valor usado"],
            ["Chile", "Mortalidade", "Valor negativo", "19,3"],
            ["Tanzânia", "Mortalidade", "Ausente", "19,3"],
            ["Bangladesh", "Renda", "Código 99999", "10.180"],
            ["Nepal", "Esgoto", "Código 99999", "58,6%"],
            ["Ruanda", "Esgoto", "Ausente", "58,6%"],
            ["Jordânia", "Inflação", "Ausente", "5,265%"]
        ], [0.20, 0.24, 0.29, 0.27]),
        p("Usamos a regra de 1,5 vez o intervalo interquartil para localizar valores extremos. Ela sinalizou quatro registros de mortalidade, oito de renda e cinco de inflação. Não apareceu nenhum no acesso a esgoto. Esse critério serviu para inspeção, sem excluir automaticamente os países."),
        p("Mantivemos os extremos de mortalidade e renda, pois eles podem representar diferenças reais que interessam ao problema. Excluir os maiores valores de mortalidade, por exemplo, poderia retirar justamente países que precisam de ajuda. Nesses dois indicadores, reduzimos a influência dos extremos por transformação logarítmica."),
        p("Na inflação, limitamos apenas a cauda superior ao percentil 99 dos valores válidos, equivalente a 98,8%. Isso afetou a Nigéria, com 104%, e a Turquia, com 100.000%. O valor turco é muito discrepante, mas a base não permite confirmar sua origem. A limitação controla seu peso no cálculo sem afirmar qual seria o valor correto."),
        p("Os valores negativos de inflação foram preservados, pois podem representar deflação. Também preservamos os dados originais e registramos separadamente as alterações. Não aplicamos a regra de 0 a 100 à inflação: ela é uma taxa de variação e pode superar 100%.")
    ],
    [
        h("3 Assimetria, correlação e distância"),
        p("Aplicamos logaritmo natural de 1 mais o valor à mortalidade e à renda. Na inflação, após a limitação superior, usamos a transformação de Yeo Johnson, que aceita valores negativos. O acesso a esgoto foi mantido sem transformação. A tabela mostra a assimetria antes e depois desse tratamento."),
        tabela(linhas_assimetria, [0.54, 0.23, 0.23]),
        p("Depois, aplicamos o StandardScaler às quatro variáveis. Cada uma passou a ter média zero e desvio padrão um. Sem esse ajuste, a escala do saneamento teria muito mais peso que a renda já transformada. A distância escolhida foi a euclidiana, compatível com o KMeans e com o método hierárquico de Ward."),
        figura("01_correlacoes.png", 13.4, 7.9, "Figura 1. Correlação de Spearman entre os valores válidos, antes do preenchimento."),
        p("Escolhemos Spearman por captar relações monotônicas e reduzir a influência da magnitude dos extremos, usando os pares disponíveis. Mortalidade e saneamento apresentaram relação forte, de aproximadamente −0,95. Renda e saneamento tiveram correlação de 0,92. A inflação teve relações de menor intensidade, entre −0,44 e 0,49 com os demais indicadores."),
        p("Mantivemos saúde, renda e saneamento porque apontam necessidades e ações diferentes. Ainda assim, reconhecemos a sobreposição: padronizar as variáveis não elimina sua correlação. O resultado dá bastante peso à vulnerabilidade estrutural, e a inflação complementa esse perfil. Não interpretamos os quatro indicadores como dimensões independentes.")
    ],
    [
        h("4 Escolha do número de grupos"),
        p("Executamos o KMeans com valores de k entre 2 e 8, usando 50 inicializações e semente 42. Comparamos a inércia, que mede a dispersão dentro dos grupos, e a silhueta, que avalia a separação entre eles. Quanto maior a silhueta, melhor a separação na representação analisada."),
        figura("02_escolha_k.png", 16.5, 6.23, "Figura 2. Avaliação de k. O ponto destacado corresponde à escolha de três grupos."),
        tabela(linhas_k, [0.22, 0.28, 0.26, 0.24]),
        p("A maior silhueta foi obtida com dois grupos: 0,450. Portanto, três grupos não foram a melhor solução por esse critério isolado. O gráfico de inércia também não apresenta um cotovelo perfeitamente definido. De dois para três grupos, a inércia caiu cerca de 30,2%; de três para quatro, a queda foi de 16,2%."),
        p("Escolhemos três grupos porque a divisão em apenas dois blocos reunia 92 países em uma mesma faixa, misturando necessidades muito diferentes. Com três, conseguimos distinguir atendimento mais urgente, apoio focalizado e acompanhamento, mantendo grupos de 49, 65 e 53 países."),
        p("Quatro grupos tiveram silhueta de 0,400, mas criaram um grupo pequeno, com cinco países, muito influenciado pela inflação. Consideramos três grupos uma escolha operacional mais clara. Essa decisão combina a avaliação numérica com a utilidade para a ONG e não deve ser confundida com uma prova de que existem exatamente três tipos de países.")
    ],
    [
        h("5 Características dos grupos"),
        p("A tabela apresenta as medianas de cada grupo na escala original dos indicadores, após o preenchimento. Usamos a mediana para descrever o país típico de cada perfil sem deixar que poucos valores extremos dominem a leitura."),
        tabela(linhas_perfis, [0.31, 0.23, 0.23, 0.23]),
        figura("03_perfis.png", 16.5, 9.17, "Figura 3. Distribuição dos valores observados válidos por grupo. Renda e inflação usam escalas logarítmicas; os pontos extremos foram mantidos."),
        p("No grupo com necessidades mais graves, a mortalidade é mais alta, a renda é menor e a cobertura mediana de esgoto é de 26,3%. Recomendamos concentrar a primeira etapa da ajuda em saúde infantil, prevenção de doenças e saneamento básico."),
        p("O grupo intermediário tem mortalidade menor e renda mais alta, mas ainda apresenta lacunas importantes. O apoio pode ser direcionado a serviços específicos e à proteção de famílias afetadas pelo aumento dos preços. A escolha da ação deve considerar os quatro indicadores de cada país, não apenas a mediana do grupo."),
        p("O grupo com melhores condições relativas tem maior renda e melhor cobertura de saneamento. Nossa proposta é manter acompanhamento e apoio pontual, sem fazer dele o foco inicial do fundo. Isso não significa ausência de pobreza ou de crises locais.")
    ],
    [
        h("6 Comparação com o agrupamento hierárquico"),
        p("Aplicamos o agrupamento hierárquico de Ward à mesma matriz padronizada e fizemos um corte em três grupos. Ward reúne conjuntos buscando o menor aumento da variabilidade interna. No dendrograma, junções mais altas representam a união de grupos mais diferentes."),
        figura("04_dendrograma.png", 16.5, 7.33, "Figura 4. Dendrograma de Ward condensado em 25 ramos finais para facilitar a leitura."),
        p("Os últimos ramos mostram separações amplas, mas o dendrograma não determina sozinho a quantidade de perfis. O corte em três grupos permite comparar Ward e KMeans sob a mesma decisão operacional. Ward apresentou silhueta de 0,371, ante 0,390 no KMeans."),
        tabela([
            ["KMeans / Ward", "Mais graves", "Intermediárias", "Melhores condições"],
            ["Mais graves", "46", "3", "0"],
            ["Intermediárias", "1", "60", "4"],
            ["Melhores condições", "0", "4", "49"]
        ], [0.31, 0.22, 0.23, 0.24]),
        p("Após alinhar os nomes dos grupos, 155 dos 167 países ficaram no mesmo perfil nos dois métodos, equivalente a 92,8%. O índice Rand ajustado, ou ARI, foi 0,788. Esse índice compara as divisões descontando a concordância esperada ao acaso; o valor 1 indica divisões iguais."),
        p("Os dois métodos colocaram 46 países no grupo de necessidades mais graves. Índia, Nepal e Nigéria ficaram nesse grupo apenas no KMeans, enquanto Vanuatu entrou nele apenas em Ward. Esses quatro casos merecem revisão individual. A divergência não é motivo suficiente para negar ajuda."),
        p("O Nepal também teve saneamento preenchido pela mediana, o que exige atenção adicional. Omã foi o único país com silhueta individual negativa no KMeans, aproximadamente −0,032, indicando proximidade com outro perfil. A planilha de resultados identifica as divergências e os valores preenchidos.")
    ],
    [
        h("7 Verificação das escolhas"),
        p("Para verificar se o resultado dependia de uma única decisão, repetimos o agrupamento com mudanças no tratamento dos dados. A tabela compara cada cenário com a solução principal. O ARI mede a semelhança entre as divisões, e a última coluna conta mudanças após alinhar os grupos."),
        tabela(linhas_sensibilidade, [0.65, 0.15, 0.20]),
        p("Os testes com outra limitação da inflação e com preenchimento por cinco vizinhos produziram resultados próximos do principal. No teste de vizinhos, as variáveis foram padronizadas antes da imputação para que a renda não dominasse a busca por países semelhantes. A classificação mudou para apenas um país."),
        p("Considerar a inflação da Turquia como ausente não alterou os grupos. Ao usar somente os 161 países com quatro valores válidos, os países restantes também conservaram seus perfis. Esse teste confirma a estabilidade dos casos completos, mas não valida os valores estimados dos seis países que foram retirados."),
        p("O tratamento da assimetria fez diferença: sem ele, 64 países mudaram de grupo. Sem o escalonamento final, 17 mudaram. Isso mostra que a preparação influencia a distância entre os países e precisa ser justificada. As silhuetas de representações diferentes não devem ser comparadas como se medissem exatamente o mesmo problema."),
        p("Repetimos ainda o KMeans com as sementes 0, 7, 21, 84 e 123, sempre com 50 inicializações. Todas produziram a mesma divisão, com ARI igual a 1. Essa verificação reduz a preocupação com a inicialização aleatória, mas não comprova que os perfis representam a situação atual dos países."),
        p("A principal limitação continua sendo a base: há indicadores correlacionados, valores preenchidos, registros suspeitos e ausência de data de referência. Como não existem rótulos de prioridade corretos para comparação, a avaliação é interna e exploratória. Não há uma medida de acurácia da recomendação.")
    ],
    [
        h("8 Recomendação à ONG"),
        p("Recomendamos iniciar a avaliação para ajuda pelo grupo de 49 países com necessidades mais graves. A combinação de mortalidade elevada, renda baixa e pouco acesso a esgoto sustenta essa escolha. Dentro desse grupo, os 46 países também identificados por Ward formam o conjunto com maior concordância entre os métodos."),
        p("Os países do grupo prioritário são apresentados em ordem alfabética, sem ordem de atendimento:"),
        p(", ".join(NOMES) + "."),
        p("A primeira frente de atuação deve combinar saúde infantil e saneamento. A inflação ajuda a planejar a compra de insumos e a continuidade do apoio, mas não substitui a verificação dos preços de alimentos. Para o grupo intermediário, propomos projetos voltados às carências observadas. Para o grupo com melhores condições relativas, acompanhamento e atendimento de situações específicas."),
        p("Antes de liberar recursos, a ONG deve confirmar a situação dos países, revisar os valores preenchidos e verificar as divergências entre métodos, especialmente Índia, Nepal, Nigéria e Vanuatu. Também precisa considerar população atendida, custo das ações e capacidade local de execução."),
        p("Não definimos valores ou percentuais de distribuição do fundo porque os arquivos não informam orçamento, custos ou tamanho da população beneficiária. Os indicadores nacionais também escondem desigualdades internas e não permitem concluir onde estão as famílias mais vulneráveis."),
        p("Concluímos que o agrupamento é útil para organizar a decisão inicial. A recomendação é priorizar o perfil de maior necessidade, validar os casos incertos e adaptar a ajuda ao problema de cada país. O código e os arquivos de resultados permitem reproduzir e revisar todas as etapas."),
        h("Materiais utilizados"),
        p("Base paises_help_international.csv, fornecida para a atividade, com 167 países e 17 indicadores."),
        p("Apresentação Aula03_Projeto1_Lancamento_Mineracao.pptx. Projeto 1: Priorização de ajuda humanitária. Material da disciplina de Mineração de Dados."),
        p("Processamento em Python com pandas, NumPy, SciPy, scikit learn e Matplotlib. Todas as tabelas e figuras foram calculadas a partir da base fornecida.")
    ]
]


def criar_pdf():
    fontes = Path("C:/Windows/Fonts")
    regular, negrito = "Times-Roman", "Times-Bold"
    if (fontes / "times.ttf").exists():
        pdfmetrics.registerFont(TTFont("TimesLocal", str(fontes / "times.ttf")))
        pdfmetrics.registerFont(TTFont("TimesLocalBold", str(fontes / "timesbd.ttf")))
        regular, negrito = "TimesLocal", "TimesLocalBold"
    estilos = {
        "p": ParagraphStyle("corpo", fontName=regular, fontSize=11.1, leading=14.7,
                            alignment=TA_JUSTIFY, spaceAfter=8),
        "h": ParagraphStyle("secao", fontName=negrito, fontSize=14, leading=17,
                            alignment=TA_LEFT, spaceBefore=2, spaceAfter=12),
        "titulo": ParagraphStyle("titulo", fontName=negrito, fontSize=21, leading=25,
                                 alignment=TA_CENTER, spaceAfter=7),
        "subtitulo": ParagraphStyle("subtitulo", fontName=regular, fontSize=12, leading=15,
                                    alignment=TA_CENTER, spaceAfter=21),
        "celula": ParagraphStyle("celula", fontName=regular, fontSize=10.2, leading=12.6),
        "cabecalho": ParagraphStyle("cabecalho", fontName=negrito, fontSize=10.1, leading=12.4),
        "legenda": ParagraphStyle("legenda", fontName=regular, fontSize=9.1, leading=11.5,
                                  alignment=TA_CENTER, spaceAfter=10)
    }
    largura = A4[0] - 2 * 56.7
    historia = []
    for n, pagina in enumerate(paginas):
        if n:
            historia.append(PageBreak())
        for item in pagina:
            tipo = item[0]
            if tipo in ["p", "h", "titulo", "subtitulo"]:
                historia.append(Paragraph(escape(item[1]), estilos[tipo]))
            elif tipo == "tabela":
                linhas = [[Paragraph(escape(str(c)).replace("\n", "<br/>"), estilos["cabecalho" if i == 0 else "celula"])
                           for c in linha] for i, linha in enumerate(item[1])]
                t = Table(linhas, colWidths=[v * largura for v in item[2]], repeatRows=1, hAlign="CENTER")
                t.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e9e9e9")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.HexColor("#777777")),
                    ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                    ("LEFTPADDING", (0, 0), (-1, -1), 7),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6)
                ]))
                historia.extend([t, Spacer(1, 12)])
            elif tipo == "figura":
                historia.append(Image(str(RESULTADOS / item[1]), width=item[2] * 28.3465, height=item[3] * 28.3465))
                historia.append(Paragraph(escape(item[4]), estilos["legenda"]))

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFont(regular, 9)
        canvas.setFillColor(colors.HexColor("#555555"))
        canvas.drawString(56.7, 29, "Projeto 1 | Mineração de Dados")
        canvas.drawRightString(A4[0] - 56.7, 29, str(doc.page))
        canvas.restoreState()

    doc = SimpleDocTemplate(str(RAIZ / "Relatorio_Ajuda_Humanitaria.pdf"), pagesize=A4,
                            leftMargin=56.7, rightMargin=56.7, topMargin=48, bottomMargin=47,
                            title="Priorização de ajuda humanitária", author="",
                            subject="Projeto 1 de Mineração de Dados")
    doc.build(historia, onFirstPage=rodape, onLaterPages=rodape)


def criar_word():
    doc = Document()
    secao = doc.sections[0]
    secao.page_height = Cm(29.7)
    secao.page_width = Cm(21)
    secao.top_margin = Cm(1.7)
    secao.bottom_margin = Cm(1.7)
    secao.left_margin = Cm(2)
    secao.right_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.paragraph_format.line_spacing = 1.08
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.widow_control = True
    for style in ["Title", "Heading 1", "Subtitle", "Caption"]:
        doc.styles[style].font.name = "Times New Roman"
        doc.styles[style].font.color.rgb = RGBColor(0, 0, 0)
    doc.styles["Heading 1"].font.size = Pt(14)
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(0)
    doc.styles["Heading 1"].paragraph_format.space_after = Pt(10)
    doc.styles["Title"].font.size = Pt(21)
    doc.styles["Caption"].font.size = Pt(9)
    doc.styles["Caption"].font.italic = False
    doc.core_properties.title = "Priorização de ajuda humanitária"
    doc.core_properties.author = ""
    doc.core_properties.subject = "Projeto 1 de Mineração de Dados"
    doc.core_properties.comments = ""
    for n, pagina in enumerate(paginas):
        if n:
            doc.add_page_break()
        for item in pagina:
            tipo = item[0]
            if tipo in ["p", "h", "titulo", "subtitulo"]:
                estilo = {"p": "Normal", "h": "Heading 1", "titulo": "Title", "subtitulo": "Subtitle"}[tipo]
                par = doc.add_paragraph(item[1], style=estilo)
                par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if tipo == "p" else WD_ALIGN_PARAGRAPH.LEFT
                if tipo in ["titulo", "subtitulo"]:
                    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif tipo == "tabela":
                t = doc.add_table(rows=len(item[1]), cols=len(item[1][0]))
                t.autofit = False
                t.style = "Table Grid"
                for coluna, proporcao in zip(t.columns, item[2]):
                    coluna.width = Cm(17 * proporcao)
                for i, linha in enumerate(item[1]):
                    trpr = t.rows[i]._tr.get_or_add_trPr()
                    sem_quebra = OxmlElement("w:cantSplit")
                    trpr.append(sem_quebra)
                    for j, valor in enumerate(linha):
                        celula = t.cell(i, j)
                        celula.width = Cm(17 * item[2][j])
                        celula.text = str(valor)
                        for par in celula.paragraphs:
                            par.paragraph_format.space_after = Pt(5)
                            par.paragraph_format.space_before = Pt(5)
                            par.paragraph_format.line_spacing = 1
                            for run in par.runs:
                                run.font.size = Pt(10)
                                run.bold = i == 0
                        if i == 0:
                            sombra = OxmlElement("w:shd")
                            sombra.set(qn("w:fill"), "E9E9E9")
                            celula._tc.get_or_add_tcPr().append(sombra)
                doc.add_paragraph().paragraph_format.space_after = Pt(1)
            elif tipo == "figura":
                par = doc.add_paragraph()
                par.alignment = WD_ALIGN_PARAGRAPH.CENTER
                par.paragraph_format.space_after = Pt(2)
                par.add_run().add_picture(str(RESULTADOS / item[1]), width=Cm(item[2]), height=Cm(item[3]))
                legenda = doc.add_paragraph(item[4], style="Caption")
                legenda.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer = secao.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Projeto 1 | Mineração de Dados     ").font.size = Pt(9)
    campo = OxmlElement("w:fldSimple")
    campo.set(qn("w:instr"), "PAGE")
    footer._p.append(campo)
    doc.save(RAIZ / "Relatorio_Ajuda_Humanitaria.docx")


if __name__ == "__main__":
    criar_pdf()
    criar_word()
    print("Relatório gerado em PDF e Word.")
