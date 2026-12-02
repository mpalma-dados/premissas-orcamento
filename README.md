# 📊 Premissas macro para o orçamento: quanto o mercado erra?

> Todo fim de ano, FP&A e planejamento estratégico copiam a mediana do **Boletim Focus** para
> as premissas do orçamento. Este projeto mede **quanto essas projeções erraram nos últimos ~20 anos**
> e transforma esse erro em **faixas de premissas** e num **teste de estresse da DRE**.

![Testes](https://github.com/mpalma-dados/premissas-orcamento/actions/workflows/testes.yml/badge.svg)
![Dados](https://github.com/mpalma-dados/premissas-orcamento/actions/workflows/atualizar-dados.yml/badge.svg)

🔗 **App online:** `https://premissas-orcamento.streamlit.app/`

![Demonstração do app](docs/demo.gif)

---

## A pergunta de negócio

Se em **novembro de 2024** você fechou o orçamento de 2025 com o IPCA, a Selic, o câmbio e o PIB
do Focus, **quão longe da realidade você ficou?** E isso acontece todo ano ou foi azar?

Uma premissa pontual ("IPCA de 4,5%") esconde a incerteza. O erro histórico mostra a
**largura honesta** dessa premissa e qual indicador realmente ameaça o resultado da empresa.

## Principais resultados

Erro da premissa de novembro do ano anterior contra o realizado, de 2002 a 2025
(configuração padrão do app; dados do Focus até 27/11/2026). Erro positivo = realizado acima da projeção.

| Indicador | Viés médio | Erro absoluto médio | Faixa de 80% dos anos | Anos com realizado acima | Maior erro |
|---|---|---|---|---|---|
| IPCA | +0,91 p.p. | 1,49 p.p. | −1,25 a +3,47 p.p. | 62% | +7,44 p.p. (2002) |
| Selic (fim de ano) | +0,62 p.p. | 2,60 p.p. | −3,06 a +3,67 p.p. | 54% | +8,00 p.p. (2002) |
| Câmbio (fim de ano) | +3,24% | 16,44% | −20,82% a +29,26% | 50% | +46,25% (2015) |
| PIB | −0,13 p.p. | 1,68 p.p. | −2,53 a +2,49 p.p. | 50% | −5,50 p.p. (2020) |

1. **O câmbio é a premissa mais incerta.** O erro típico é de 16%, e a faixa de 80% dos anos
   tem cerca de 50 pontos de largura. Em 2015, o dólar fechou 46% acima do que o mercado
   projetava em novembro de 2014.
2. **A inflação erra mais para cima.** O IPCA veio acima da premissa em 62% dos anos, e a faixa é
   assimétrica: até 3,47 p.p. para cima e só 1,25 p.p. para baixo. Orçamento que copia o Focus
   tende a subestimar a inflação.
3. **Viés baixo não significa acerto.** O PIB tem viés quase zero (−0,13 p.p.), mas erra em média
   1,68 p.p. por ano: os erros para cima e para baixo se compensam. O pior ano foi 2020, com
   a pandemia (−5,5 p.p.).

**Impacto numa DRE de exemplo.** Numa empresa hipotética (receita de R$ 100 mi, 30% do custo
variável em dólar, dívida líquida de R$ 60 mi), o resultado antes do IR de 2027 fica em R$ 8,3 mi
no cenário central. Só o câmbio, dentro da faixa histórica, move o resultado em R$ 8,2 mi, quase o
lucro inteiro. No teste de estresse, com todas as premissas no lado desfavorável, a empresa
fecha com prejuízo de R$ 0,7 mi. Ajuste o perfil no app para ver o efeito no seu negócio.

Os maiores erros vêm de choques (2002, 2015, 2020, 2021). Nos anos tranquilos o Focus acerta
bem; o problema é que o orçamento não sabe de antemão se o ano será tranquilo.

## O que o app mostra

| Aba | Pergunta que responde |
|---|---|
| 📉 **Quanto o mercado erra?** | Premissa × realizado ano a ano, viés, erro médio e pior ano de cada indicador |
| 🎯 **Premissas do próximo ano** | Focus atual + faixa baixa/central/alta baseada no erro histórico (CSV para download) |
| 🧮 **Impacto na DRE** | DRE por drivers em três cenários (estresse, central e favorável) e gráfico de tornado com a premissa que mais pesa |
| ℹ️ **Metodologia** | Definições, fontes e limitações |

Os parâmetros ficam na barra lateral: mês de corte (orçamento em novembro, reforecast em junho…),
janela histórica, cobertura da faixa (50% a 90%) e correção do viés.

## Fontes de dados (100% públicas)

| Indicador | Expectativa (Focus) | Realizado (SGS/BCB) |
|---|---|---|
| IPCA | Mediana anual | Série 433, acumulada de jan a dez |
| Selic | Mediana de fim de ano | Série 432, meta no último dia do ano |
| Câmbio | Mediana de fim de ano | Série 1, PTAX venda no último dia útil |
| PIB | Mediana anual | Série 7326, variação real no ano |

- Focus: API Olinda/OData do Banco Central, recurso `ExpectativasMercadoAnuais`, com **`baseCalculo = 0`**:
  a mediana considera as projeções enviadas pelas instituições nos últimos 30 dias. A base 1, que usa
  só uma janela curta de dias recentes, é descartada. Para câmbio e Selic, fica só a variante
  "Fim do ano" (`IndicadorDetalhe`); registros antigos sem `baseCalculo` são tratados como base 0.
  O filtro está em `tratar_focus()`, no arquivo `src/coleta.py`.
- SGS: API BCData/SGS (consultas quebradas em janelas de até 10 anos, limite da API).

## Metodologia em 5 passos

1. **Premissa histórica:** para cada ano *Y*, a mediana do último Focus publicado até o fim do
   mês de corte (padrão: novembro de *Y-1*).
2. **Realizado:** o valor efetivo de *Y*, com a mesma definição usada pelo Focus.
3. **Erro:** `realizado − premissa` em p.p. (câmbio: erro relativo em %). Positivo = realizado acima.
4. **Faixa:** percentis do erro histórico aplicados à mediana atual do Focus para o ano-alvo.
5. **DRE:** volume ligado ao PIB, preço e despesas ao IPCA, parte do custo ao dólar e dívida à Selic.
   O estresse coloca cada premissa no lado da faixa que piora o resultado.

**Limitações:** amostra de ~20 anos com crises que pesam muito (2002, 2015, 2020); PIB realizado é
revisado pelo IBGE; erro passado não garante erro futuro. A faixa é ponto de partida para a
discussão de premissas, não uma previsão.

## Como rodar

```bash
git clone https://github.com/mpalma-dados/premissas-orcamento.git
cd premissas-orcamento
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m src.coleta          # baixa os dados do Banco Central (alguns minutos na 1ª vez)
streamlit run app.py          # abre o app no navegador
```

Testes (rodam sem internet, com uma API simulada):

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Estrutura

```
├── app.py                      # app Streamlit
├── src/
│   ├── config.py               # indicadores, séries e definições
│   ├── coleta.py               # APIs do Banco Central (Focus + SGS)
│   ├── analise.py              # erro histórico e faixas de premissas
│   ├── dre.py                  # DRE por drivers, estresse e sensibilidade
│   └── graficos.py             # gráficos Plotly
├── data/                       # CSVs gerados pela coleta (atualizados toda semana)
├── tests/                      # testes + API simulada
└── .github/workflows/          # testes no push + atualização semanal dos dados
```

## Atualização automática e deploy

- **GitHub Actions** roda `python -m src.coleta` toda segunda-feira (dia do Focus) e faz commit
  dos CSVs. Também dá para rodar manualmente em *Actions → Atualizar dados → Run workflow*.
  Se a API do BC recusar a conexão do runner, rode a coleta na sua máquina e faça o commit de `data/`.
- **Streamlit Community Cloud** (grátis): *New app* → escolha o repositório → arquivo `app.py`.
  Cada commit de dados novos atualiza o app.

## Próximos passos

- [ ] Premissas de IGP-M e INPC (reajustes de contratos e salários)
- [ ] Comparar o erro do Focus com o de modelos simples (ex.: "repetir o último ano")
- [ ] Simulação de Monte Carlo usando a correlação histórica entre os erros

---

Feito por Matheus Antonio Palma Silva: [LinkedIn](https://www.linkedin.com/in/matheuspalma/) · dados do Banco Central do Brasil.
