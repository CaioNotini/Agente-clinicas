"""Orçamento monotônico compartilhado pelas chamadas ao modelo em um job."""

from time import monotonic


PRAZO_SEGUNDOS = 200
MARGEM_LOCK_SEGUNDOS = 60
MINIMO_CHAMADA_SEGUNDOS = 5
MAXIMO_CHAMADA_SEGUNDOS = 60


class PrazoJobEsgotado(Exception):
    """O orçamento do job acabou ou ficou insuficiente para outra chamada."""


class ClienteComPrazo:
    def __init__(self, cliente):
        self._cliente = cliente
        self._fim = monotonic() + PRAZO_SEGUNDOS

    def saldo(self):
        return max(0, self._fim - monotonic())

    def conferir(self):
        if self.saldo() <= 0:
            raise PrazoJobEsgotado

    def completar(self, **argumentos):
        saldo = self.saldo()
        if saldo < MINIMO_CHAMADA_SEGUNDOS:
            raise PrazoJobEsgotado
        try:
            resposta = self._cliente.completar(
                **argumentos, timeout_segundos=min(MAXIMO_CHAMADA_SEGUNDOS, saldo)
            )
        except Exception:
            self.conferir()
            raise
        self.conferir()
        return resposta
