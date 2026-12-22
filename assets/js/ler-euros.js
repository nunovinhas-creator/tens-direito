/*
 * Campos em euros dos simuladores, lidos como se escreve em Portugal.
 *
 * Usam <input type="text" inputmode="decimal">. type="number" não serve:
 * recusa valores fora do step ("5634" com step 10) e lê "1.200" como 1,2.
 */

// "1.200" são mil e duzentos: ponto seguido de três algarismos é dos milhares.
// Aceita também "1 200", "1200,50" e "1200.50". Devolve null no que não é um valor.
function lerEuros(texto) {
  var t = String(texto).replace(/[\s€]/g, '').replace(/^0+(?=\d)/, '');
  if (/^([1-9]\d{0,2}(\.\d{3})+|\d+)(,\d{0,2})?$/.test(t)) {
    return parseFloat(t.replace(/\./g, '').replace(',', '.'));
  }
  return /^\d+\.\d{0,2}$/.test(t) ? parseFloat(t) : null;
}

// Lê um campo do formulário; vazio conta como 0. Se o valor não se percebe ou
// é menor do que o mínimo, mostra o aviso no próprio campo e devolve null.
function lerCampoEuros(id, minimo) {
  var campo = document.getElementById(id);
  var valor = campo.value.trim() === '' ? 0 : lerEuros(campo.value);
  if (valor !== null && valor >= (minimo || 0)) return valor;
  campo.setCustomValidity(valor === null
    ? 'Escreve o valor em euros, por exemplo 1.234,50.'
    : 'O valor tem de ser de pelo menos ' + minimo + ' €.');
  campo.reportValidity();
  // Enquanto o aviso lá estiver, o navegador não deixa voltar a calcular.
  var limpar = function () { campo.setCustomValidity(''); };
  campo.addEventListener('input', limpar, { once: true });
  campo.form.addEventListener('reset', limpar, { once: true });
  return null;
}
