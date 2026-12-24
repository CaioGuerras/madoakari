package app.madoakari.painel;

import java.util.List;

/** Roda sem Android: javac com Endereco.java e java app.madoakari.painel.EnderecoTeste */
public final class EnderecoTeste {
    private static int feitos, ruins;

    private static void igual(Object espera, Object veio, String o) {
        feitos++;
        if (!espera.equals(veio)) {
            ruins++;
            System.out.println("FALHOU " + o + ": esperava " + espera + ", veio " + veio);
        }
    }

    private static void origens(String texto, String... espera) {
        igual(List.of(espera), Endereco.de(texto).origens, "\"" + texto + "\"");
    }

    public static void main(String[] a) {
        // endereço da internet: só https
        origens("painel.exemplo.com", "https://painel.exemplo.com");
        origens(" Painel.Exemplo.com/ ", "https://painel.exemplo.com");
        origens("https://painel.exemplo.com/algo?x=1#agora", "https://painel.exemplo.com");
        origens("http://painel.exemplo.com", "https://painel.exemplo.com");
        origens("painel.exemplo.com:8443", "https://painel.exemplo.com:8443");
        origens("janela.são.exemplo", "https://janela.xn--so-sia.exemplo");
        // rede de casa: tenta com cadeado e, sem ele, http
        origens("192.168.0.10:8300", "https://192.168.0.10:8300", "http://192.168.0.10:8300");
        origens("http://192.168.0.10:8300", "http://192.168.0.10:8300");
        origens("https://192.168.0.10:8300", "https://192.168.0.10:8300");
        origens("servidor:8300", "https://servidor:8300", "http://servidor:8300");
        origens("servidor.local:8300", "https://servidor.local:8300", "http://servidor.local:8300");
        origens("[fd00::1]:8300", "https://[fd00::1]:8300", "http://[fd00::1]:8300");
        // não é endereço, ou tenta enganar
        for (String s : new String[]{"", "   ", "://", "https://", "a b@c", "eu@painel.exemplo.com", "painel.exemplo.com:99999", "painel.exemplo.com:x", "javascript:alert(1)", "file:///etc/hosts", "..", "-", "a\\b"})
            origens(s);
        origens(null);
        // o link do convite passa inteiro, com maiúsculas
        Endereco c = Endereco.de("https://painel.exemplo.com/#convite=AbCdEfGhIjKlMnOpQr-_12");
        igual("convite=AbCdEfGhIjKlMnOpQr-_12", c.convite, "convite");
        igual(List.of("https://painel.exemplo.com"), c.origens, "origem do convite");
        igual("", Endereco.de("https://painel.exemplo.com/#convite=a'b").convite, "convite torto");
        // quem é da casa
        for (String s : new String[]{"10.0.2.2", "127.0.0.1", "192.168.1.1", "172.16.0.1", "172.31.9.9", "100.64.0.1", "100.127.1.1", "169.254.1.1", "localhost", "servidor", "x.lan", "x.home.arpa", "x.internal", "[::1]", "[fe80::1]", "[fd12:3456::1]"})
            igual(true, Endereco.daCasa(s), "da casa " + s);
        for (String s : new String[]{"", "8.8.8.8", "172." + "15.0.1", "172." + "32.0.1", "100." + "63.0.1", "100." + "128.0.1", "192." + "169.0.1", "10.0.0.999", "10.evil.com", "192.168.0.1.evil.com", "local.evil.com", "xlan.com", "[2001:db8::1]", "[fc]"})
            igual(false, Endereco.daCasa(s), "de fora " + s);
        // comparar origens
        igual("https://painel.exemplo.com", Endereco.origem("https://Painel.exemplo.com:443/x#y"), "porta de praxe");
        igual("http://10.0.0.2:8300", Endereco.origem("http://10.0.0.2:8300/"), "porta própria");
        igual("https://painel.exemplo.com.evil.com", Endereco.origem("https://painel.exemplo.com.evil.com/"), "parecido");
        igual("https://outro.exemplo.com", Endereco.origem("https://painel.exemplo.com@outro.exemplo.com/"), "usuário no endereço");
        for (String s : new String[]{"about:blank", "intent://x#Intent;end", "file:///x", "madoakari://trocar", "", "data:text/html,x"})
            igual("", Endereco.origem(s), "sem origem " + s);
        igual(true, Endereco.aceita("https://painel.exemplo.com"), "aceita https");
        igual(true, Endereco.aceita("http://10.0.0.2:1"), "aceita http em casa");
        igual(false, Endereco.aceita("http://painel.exemplo.com"), "recusa http de fora");
        igual(false, Endereco.aceita(""), "recusa vazio");
        System.out.println(feitos + " conferências, " + ruins + " falhas");
        if (ruins > 0) System.exit(1);
    }
}
