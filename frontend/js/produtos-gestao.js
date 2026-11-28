const BASE_URL = "http://127.0.0.1:8000";

// Carrega as configurações de menu igual da página com o dash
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

// Funcionamanto da edição
async function carregarCategorias() {
    const nav = document.getElementById('categorias-nav');
    const selectCategoria = document.getElementById('categoria_produto');
    
    try {
        const response = await fetch(`${BASE_URL}/produtos/categorias`);
        const categorias = await response.json();

        if (selectCategoria) {
            selectCategoria.innerHTML = '<option value="">Selecione...</option>';
        }

        categorias.forEach(cat => {
            const button = document.createElement('button');
            button.className = 'categoria-card';
            button.dataset.category = cat.cod_categoria;
            button.innerHTML = `
                <span class="categoria-card__label">${cat.categoria_produto}</span>
                <span class="categoria-card__count">${cat.total_produtos} itens</span>
            `;
            button.addEventListener('click', () => {
                selecionarCategoria(button, cat.cod_categoria);
            });
            nav.appendChild(button);

            if (selectCategoria) {
                const option = document.createElement('option');
                option.value = cat.cod_categoria;
                option.textContent = cat.categoria_produto;
                selectCategoria.appendChild(option);
            }
        });

        const totalGeral = categorias.reduce((acc, c) => acc + parseInt(c.total_produtos), 0);
        document.getElementById('total-count').textContent = `${totalGeral} itens`;

    } catch (error) {
        console.error("Erro nas categorias:", error);
    }
}

async function verificarStatusCaixa() {
    const cod_loja = localStorage.getItem('loja_id');
    if (!cod_loja) return;

    try {
        const response = await fetch(`${BASE_URL}/caixa/${cod_loja}`);
        const caixa = await response.json();

        if (!caixa) {
            const valorInicial = prompt("Nenhum caixa aberto para esta loja. Digite o valor inicial para abrir o caixa:", "0.00");

            if (valorInicial !== null) {
                const res = await fetch(`${BASE_URL}/caixa/abrir-caixa`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        cod_loja: parseInt(cod_loja),
                        valor_inicial: parseFloat(valorInicial.replace(',', '.'))
                    })
                });

                if (res.ok) {
                    localStorage.setItem('valorcaixa', parseFloat(valorInicial.replace(',', '.')))
                    alert("Caixa aberto com sucesso!");
                    location.reload();
                }
            } else {
                alert("É necessário abrir o caixa para operar o sistema.");
                fazerLogout();
            }
        } else {
            document.getElementById('menu-caixa-valor').textContent = `R$ ${caixa.valor_atual.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}`;
            localStorage.setItem('cod_caixa', caixa.cod_caixa);
        }
    } catch (error) {
        console.error("Erro ao verificar caixa:", error);
    }
}

function fazerLogout() {
    localStorage.removeItem('token');
    localStorage.removeItem('usuario_nome');
    localStorage.removeItem('usuario_cargo');
    localStorage.removeItem('cod_colaborador');
    localStorage.removeItem('loja_id');
    localStorage.removeItem('loja_nome');
    window.location.href = "login.html";
}

async function carregarFragranciasForm() {
    const container = document.getElementById('lista-fragrancias');
    if (!container) return;

    try {
        const response = await fetch(`${BASE_URL}/produtos/fragrancias`);
        const fragrancias = await response.json();

        container.innerHTML = '';
        fragrancias.forEach(f => {
            const span = document.createElement('span');
            span.className = 'fragrancia-option';
            span.dataset.id = f.cod_fragrancia;
            span.textContent = f.nome_fragrancia;
            span.onclick = () => span.classList.toggle('selected');
            container.appendChild(span);
        });
    } catch (error) {
        console.error("Erro ao carregar fragrâncias:", error);
    }
}

function selecionarCategoria(elemento, id) {
    document.querySelectorAll('.categoria-card').forEach(btn => btn.classList.remove('active'));
    elemento.classList.add('active');
    carregarProdutosTabela(id === 'todas' ? null : id);
}

async function carregarProdutosTabela(categoriaId = null) {
    const tabelaBody = document.getElementById('tabela-produtos-body');
    if (!tabelaBody) return;

    const cod_loja = localStorage.getItem('loja_id');

    try {
        let url = `${BASE_URL}/produtos/`;
        if (categoriaId) url = `${BASE_URL}/produtos/categoria/${categoriaId}`;

        const [respProdutos, respEstoque] = await Promise.all([
            fetch(url),
            fetch(`${BASE_URL}/estoque/${cod_loja}`)
        ]);

        const produtos = await respProdutos.json();
        const estoqueLista = await respEstoque.json();

        // const response = await fetch(url);
        // const produtos = await response.json();

        const estoqueMap = new Map(estoqueLista.map(e => [e.cod_produto, e]));
        
        tabelaBody.innerHTML = '';

        produtos.forEach(prod => {
            const info = estoqueMap.get(prod.cod_produto);
            const qtd = info ? info.quantidade_atual : 0;
            const minimo = info ? info.estoque_minimo : 0;
            const baixo = qtd <= minimo;

            const tr = document.createElement('tr');
            const statusClass = prod.ativo ? 'tag--sucesso' : 'tag--cuidado';
            const statusText = prod.ativo ? 'Ativo' : 'Inativo';
            
            if (!prod.ativo) {
                tr.classList.add('produto-row--inativo');
            }

            tr.innerHTML = `
                <td>
                    <div class="produto-info-cell">
                        <img src="${BASE_URL}${prod.url_imagem}" alt="${prod.nome_produto}" class="produto-img-mini">
                        <span>${prod.nome_produto}</span>
                    </div>
                </td>
                <td>${prod.marca}</td>
                <td><span class="tag">${prod.categoria_produto || 'Geral'}</span></td>
                <td>${prod.preco_unitario.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })}</td>
                <td><span class="tag ${statusClass}">${statusText}</span></td>
                <td>
                    <span class="estoque-valor ${classeEstoque(qtd, minimo)}">${qtd}</span>
                </td>
                <td style="text-align: center;">
                    <button class="btn-icon" onclick="prepararEdicao(${prod.cod_produto})" title="Editar">
                        <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M11 4H4a2 2 0 00-2 2v14a2 2 0 002 2h14a2 2 0 002-2v-7M18.5 2.5a2.121 2.121 0 113 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>
                    </button>
                </td>
            `;
            tabelaBody.appendChild(tr);
        });
    } catch (error) {
        console.error("Erro ao carregar produtos:", error);
    }
}

function classeEstoque(qtd, minimo) {
    if (qtd <= minimo) return 'estoque-baixo';
    if (qtd <= minimo * 1.5) return 'estoque-atencao';
    return 'estoque-ok';
}

async function salvarProduto(event) {
    if (event) event.preventDefault();
    
    const cod_produto = document.getElementById('cod_produto').value;
    const mensagemConfirma = cod_produto ? "Deseja salvar as alterações neste produto?" : "Deseja cadastrar este novo produto?";
    
    if (!confirm(mensagemConfirma)) return;


    const fragranciasSelecionadas = Array.from(document.querySelectorAll('.fragrancia-option.selected'))
        .map(el => parseInt(el.dataset.id));
    const arquivoImagem = document.getElementById('imagem_produto').files[0];

    const formData = new FormData();
    formData.append('cod_produto', cod_produto);
    formData.append('nome_produto', document.getElementById('nome_produto').value);
    formData.append('marca', document.getElementById('marca_produto').value);
    formData.append('descricao', document.getElementById('descricao_produto').value);
    formData.append('preco_unitario', document.getElementById('preco_produto').value);
    formData.append('cod_categoria', document.getElementById('categoria_produto').value);
    formData.append('ativo', document.getElementById('ativo').checked);
    formData.append('fragrancias', JSON.stringify(fragranciasSelecionadas));

    if (cod_produto) {
        formData.append('url_imagem_atual', document.getElementById('url_imagem_atual').value);
    }

    if (arquivoImagem) {
        formData.append('imagem', arquivoImagem);
    }
    
    // console.log(formData)
    // confirm(formData)

    try {
        const url = cod_produto 
            ? `${BASE_URL}/produtos/atualizar/${cod_produto}` 
            : `${BASE_URL}/produtos/novo_produto`;
            
        const method = cod_produto ? 'PUT' : 'POST';

        const response = await fetch(url, {
            method: method,
            body: formData // Sem headers Content-Type, o browser define como multipart/form-data
        });

        if (response.ok) {
            let mensagem = cod_produto ? "Produto atualizado!" : "Produto cadastrado!";
            let aviso = false;

            if (cod_produto) {
                const estoqueData = new FormData();
                estoqueData.append('cod_produto', cod_produto);
                estoqueData.append('cod_loja', localStorage.getItem('loja_id'));
                estoqueData.append('estoque_minimo', Math.max(0, parseInt(document.getElementById('estoque_minimo').value) || 0));

                const respEstoque = await fetch(`${BASE_URL}/estoque/minimo`, {
                    method: 'POST',
                    body: estoqueData
                });

                if (!respEstoque.ok) {
                    mensagem = "Produto atualizado, mas o estoque mínimo não foi salvo.";
                    aviso = true;
                }
            }

            mostrarToast(mensagem, aviso ? 'aviso' : 'sucesso');
            limparFormulario();
            carregarProdutosTabela();
            carregarCategorias();
        }
    } catch (error) {
        console.error("Erro ao salvar:", error);
        alert("Erro ao salvar produto");
    }
}

function limparFormulario() {
    document.getElementById('form-produto').reset();
    document.getElementById('cod_produto').value = '';
    document.getElementById('url_imagem_atual').value = '';
    document.getElementById('imagem_produto').value = '';
    document.getElementById('preview-imagem').src = `${BASE_URL}/static/products/padrao.png`;
    document.getElementById('titulo-formulario').textContent = 'Novo produto';
    document.getElementById('grupo-estoque-minimo').style.display = 'none';
    document.getElementById('estoque_minimo').value = '';
    document.querySelectorAll('.fragrancia-option').forEach(el => el.classList.remove('selected'));

    const grupoHistorico = document.getElementById('grupo-historico-precos');
    grupoHistorico.style.display = 'none';
    grupoHistorico.open = false;
    document.getElementById('historico-precos-lista').innerHTML = '';
}

document.getElementById('btn-limpar-form').addEventListener('click', async () => {
    if (confirm("Deseja realmente limpar o formulário?")) {
        limparFormulario();
    }
})

document.getElementById('form-produto').addEventListener('submit', salvarProduto);

async function prepararEdicao(id) {
    try {
        const response = await fetch(`${BASE_URL}/produtos/${id}`);
        const prod = await response.json();

        document.getElementById('cod_produto').value = prod.id || prod.cod_produto;
        document.getElementById('nome_produto').value = prod.nome || prod.nome_produto;
        document.getElementById('marca_produto').value = prod.marca;
        document.getElementById('preco_produto').value = prod.preco || prod.preco_unitario;
        document.getElementById('descricao_produto').value = prod.descricao || '';
        document.getElementById('ativo').checked = prod.ativo;
        
        if (prod.cod_categoria) {
            document.getElementById('categoria_produto').value = prod.cod_categoria;
        }

        if (prod.url_imagem) {
            document.getElementById('preview-imagem').src = `${BASE_URL}${prod.url_imagem}`;
            document.getElementById('url_imagem_atual').value = prod.url_imagem;
        }

        const respEstoque = await fetch(`${BASE_URL}/estoque/${localStorage.getItem('loja_id')}`);
        const estoque = await respEstoque.json();
        const itemEstoque = Array.isArray(estoque)
            ? estoque.find(e => e.cod_produto === prod.cod_produto)
            : null;

        document.getElementById('estoque_minimo').value = itemEstoque ? itemEstoque.estoque_minimo : 0;
        document.getElementById('grupo-estoque-minimo').style.display = 'flex';

        document.querySelectorAll('.fragrancia-option').forEach(el => {
            const fragId = parseInt(el.dataset.id);
            const possui = prod.fragrancias.some(f => f.cod_fragrancia === fragId);
            el.classList.toggle('selected', possui);
        });

        document.getElementById('titulo-formulario').textContent = 'Editando produto';
        carregarHistoricoPrecos(prod.cod_produto);
        window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (error) {
        console.error("Erro ao carregar para edição:", error);
    }
}

async function carregarHistoricoPrecos(cod_produto) {
    const container = document.getElementById('historico-precos-lista');
    const grupo = document.getElementById('grupo-historico-precos');
    if (!container || !grupo) return;

    try {
        const response = await fetch(`${BASE_URL}/produtos/${cod_produto}/historico-precos`);
        const historico = await response.json();

        grupo.style.display = 'block';
        grupo.open = false;

        if (!historico.length) {
            container.innerHTML = '<p class="historico-precos__vazio">Nenhuma alteração registrada.</p>';
            return;
        }

        container.innerHTML = historico.map(h => {
            const data = new Date(h.alterado_em).toLocaleDateString('pt-BR');
            const moeda = valor => Number(valor).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
            return `
                <div class="historico-preco">
                    <span class="historico-preco__data">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/></svg>
                        ${data}
                    </span>
                    <span class="historico-preco__valores">
                        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20.59 13.41 13.42 20.58a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><circle cx="7" cy="7" r="1.5"/></svg>
                        ${moeda(h.preco_anterior)} → ${moeda(h.preco_novo)}
                    </span>
                </div>`;
        }).join('');
    } catch (error) {
        console.error("Erro ao carregar histórico de preços:", error);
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
    carregarCategorias();
    carregarFragranciasForm();
    carregarProdutosTabela();
    limparFormulario();

    document.getElementById('imagem_produto').addEventListener('change', function() {
        const file = this.files[0];
        if (file) {
            const reader = new FileReader();
            reader.onload = (e) => document.getElementById('preview-imagem').src = e.target.result;
            reader.readAsDataURL(file);
        }
    });

    const btnTodas = document.querySelector('[data-category="todas"]');
    if (btnTodas) {
        btnTodas.addEventListener('click', () => selecionarCategoria(btnTodas, 'todas'));
    }
});

async function ajustarEstoque(cod_produto, nome_produto) {
    const cod_loja = localStorage.getItem('loja_id');
    const valor = prompt(`Ajustar estoque de "${nome_produto}"\nDigite a quantidade (use negativo para saída, ex: -5):`, "0");

    if (valor === null || valor.trim() === "" || isNaN(valor)) return;

    const motivo = prompt("Motivo do ajuste:", "Ajuste manual") || "Ajuste manual";

    try {
        const formData = new FormData();
        formData.append("cod_produto", cod_produto);
        formData.append("cod_loja", parseInt(cod_loja));
        formData.append("quantidade", parseInt(valor));
        formData.append("motivo", motivo);

        const response = await fetch(`${BASE_URL}/estoque/ajustar`, {
            method: "POST",
            body: formData
        });

        if (response.ok) {
            mostrarToast("Estoque ajustado com sucesso!");
            carregarProdutosTabela();
        } else {
            const erro = await response.json();
            alert(`Erro: ${erro.detail}`);
        }
    } catch (error) {
        console.error("Erro ao ajustar estoque:", error);
    }
}


//                     // <button class="btn-icon" onclick="ajustarEstoque(${prod.cod_produto}, '${prod.nome_produto}')" title="Ajustar estoque">
                    //     <svg width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24"><path d="M12 4v16m8-8H4"/></svg>
                    // </button>