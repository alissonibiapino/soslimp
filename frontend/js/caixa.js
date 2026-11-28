const BASE_URL = "http://127.0.0.1:8000";

function exibirData() {
    const agora = new Date();
    const opcoes = { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' };
    let dataExtenso = new Intl.DateTimeFormat('pt-BR', opcoes).format(agora);
    dataExtenso = dataExtenso.charAt(0).toUpperCase() + dataExtenso.slice(1);
    document.getElementById('menu-data').textContent = dataExtenso.replace(',', '');
}

function atualizarRelogio() {
    const agora = new Date();
    document.getElementById('menu-hora').textContent = agora.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
}

async function verificarStatusCaixa() {
    const cod_loja = localStorage.getItem('loja_id');
    if (!cod_loja) return;

    try {
        const response = await fetch(`${BASE_URL}/caixa/${cod_loja}`);
        const caixa = await response.json();

        if (caixa) {
            document.getElementById('menu-caixa-valor').textContent = `R$ ${caixa.valor_atual.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}`;
        }
    } catch (error) {
        console.error("Erro ao verificar caixa:", error);
    }
}

const PAGINA_HISTORICO = 20;
let offsetHistorico = 0;
let temMaisHistorico = true;
let carregandoHistorico = false;
let mesAtual = null;

const formatarMoeda = valor =>
    Number(valor).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });

function finalizarMes(mes) {
    if (!mes) return;
    const plural = mes.total === 1 ? '' : 's';
    mes.celula.textContent = `${mes.label} • ${mes.total} fechamento${plural} • Diferença ${formatarMoeda(mes.soma)}`;
}

function montarLinha(caixa) {
    const abertura = Number(caixa.valor_inicial);
    const fechado = caixa.status_caixa === 'FECHADO';
    const fechamento = fechado && caixa.valor_final != null ? Number(caixa.valor_final) : null;
    const diferenca = fechado && caixa.diferenca != null ? Number(caixa.diferenca) : null;

    const tr = document.createElement('tr');
    tr.innerHTML = `
        <td>${new Date(caixa.data_abertura).toLocaleString('pt-BR')}</td>
        <td>${formatarMoeda(abertura)}</td>
        <td>${fechamento === null ? '—' : formatarMoeda(fechamento)}</td>
        <td style="${diferenca !== null && diferenca < 0 ? 'color: var(--cor-cuidado)' : ''}">
            ${diferenca === null ? '—' : formatarMoeda(diferenca)}
        </td>
        <td>
            <span class="tag ${caixa.status_caixa === 'ABERTO' ? 'tag--sucesso' : 'tag--neutro'}">
                ${caixa.status_caixa}
            </span>
        </td>
    `;
    return tr;
}

async function carregarHistorico() {
    const tabelaBody = document.getElementById('tabela-caixa-body');
    const btn = document.getElementById('btn-carregar-mais');
    const cod_loja = localStorage.getItem('loja_id');

    if (!tabelaBody || !cod_loja || carregandoHistorico || !temMaisHistorico) return;

    const primeiraPagina = offsetHistorico === 0;
    carregandoHistorico = true;
    btn.disabled = true;

    try {
        const response = await fetch(`${BASE_URL}/caixa/historico/${cod_loja}?limit=${PAGINA_HISTORICO}&offset=${offsetHistorico}`);
        const caixas = await response.json();

        offsetHistorico += caixas.length;
        temMaisHistorico = caixas.length === PAGINA_HISTORICO;

        if (primeiraPagina && caixas.length === 0) {
            tabelaBody.innerHTML = '<tr><td colspan="5" class="tabela-vazia">Nenhum fechamento registrado.</td></tr>';
            btn.hidden = true;
            return;
        }

        caixas.forEach(caixa => {
            const chave = caixa.data_abertura.slice(0, 7);

            if (mesAtual && mesAtual.chave !== chave) {
                finalizarMes(mesAtual);
                mesAtual = null;
            }

            if (!mesAtual) {
                const label = new Date(`${chave}-01T00:00:00`)
                    .toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' });
                const trMes = document.createElement('tr');
                trMes.className = 'mes-linha';
                trMes.innerHTML = '<td colspan="5"></td>';
                tabelaBody.appendChild(trMes);
                mesAtual = {
                    chave,
                    label: label.charAt(0).toUpperCase() + label.slice(1),
                    celula: trMes.firstElementChild,
                    total: 0,
                    soma: 0
                };
            }

            mesAtual.total += 1;
            if (caixa.status_caixa === 'FECHADO' && caixa.diferenca != null) {
                mesAtual.soma += Number(caixa.diferenca);
            }
            tabelaBody.appendChild(montarLinha(caixa));
        });

        if (!temMaisHistorico && mesAtual) {
            finalizarMes(mesAtual);
            mesAtual = null;
        }

        btn.hidden = !temMaisHistorico;
    } catch (error) {
        console.error('Erro ao carregar histórico:', error);
    } finally {
        carregandoHistorico = false;
        btn.disabled = false;
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const token = localStorage.getItem('token');
    if (!token) {
        window.location.href = "login.html";
        return;
    }

    document.getElementById('loja-nome').textContent = localStorage.getItem('loja_nome');

    exibirData();
    atualizarRelogio();
    setInterval(atualizarRelogio, 60000);
    verificarStatusCaixa();
    carregarHistorico();
    document.getElementById('btn-carregar-mais').addEventListener('click', carregarHistorico);

});
