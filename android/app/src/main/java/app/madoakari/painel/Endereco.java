package app.madoakari.painel;

import java.net.IDN;
import java.net.URI;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** O que a pessoa escreveu vira endereço. Só Java puro, para dar para testar fora do celular. */
final class Endereco {
    private static final Pattern IP = Pattern.compile("(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})");
    private static final Pattern CONVITE = Pattern.compile("#(convite=[A-Za-z0-9_-]{16,64})$");

    /** Tentar nesta ordem. Vazio: não parece endereço. */
    final List<String> origens;
    /** "convite=…" quando a pessoa colou o link do convite; senão "". */
    final String convite;

    private Endereco(List<String> origens, String convite) {
        this.origens = origens;
        this.convite = convite;
    }

    static Endereco de(String texto) {
        String t = texto == null ? "" : texto.replaceAll("[\\s\\p{Cf}]", "");
        Matcher m = CONVITE.matcher(t);
        String convite = m.find() ? m.group(1) : "";
        String s = t.toLowerCase(java.util.Locale.ROOT);
        boolean http = s.startsWith("http://"), https = s.startsWith("https://");
        String resto = s.substring(https ? 8 : http ? 7 : 0).split("[/?#]", 2)[0];
        String lugar = lugar(resto);
        if (lugar.isEmpty()) return new Endereco(List.of(), convite);
        boolean emCasa = daCasa(host("http://" + lugar));
        List<String> origens = https || !emCasa ? List.of("https://" + lugar)
                : http ? List.of("http://" + lugar) : List.of("https://" + lugar, "http://" + lugar);
        return new Endereco(origens, convite);
    }

    /** "nome:porta" limpo, ou "" se não der para usar. */
    private static String lugar(String s) {
        try {
            String nome = s, porta = "";
            int p = s.lastIndexOf(':');
            if (p > s.lastIndexOf(']')) {
                nome = s.substring(0, p);
                int n = Integer.parseInt(s.substring(p + 1));
                if (n < 1 || n > 65535) return "";
                porta = ":" + n;
            }
            if (!nome.startsWith("[")) nome = IDN.toASCII(nome, IDN.USE_STD3_ASCII_RULES);
            URI u = new URI("http://" + nome + porta);
            return u.getHost() == null || u.getUserInfo() != null ? "" : u.getHost() + porta;
        } catch (Exception e) {
            return "";
        }
    }

    static String host(String origem) {
        try {
            String h = new URI(origem).getHost();
            return h == null ? "" : h.toLowerCase(java.util.Locale.ROOT);
        } catch (Exception e) {
            return "";
        }
    }

    /** Rede de casa ou VPN própria: só nelas o http sem cadeado passa. */
    static boolean daCasa(String host) {
        Matcher m = IP.matcher(host);
        if (m.matches()) {
            int a = Integer.parseInt(m.group(1)), b = Integer.parseInt(m.group(2));
            for (int i = 1; i < 5; i++) if (Integer.parseInt(m.group(i)) > 255) return false;
            return a == 10 || a == 127 || a == 192 && b == 168 || a == 172 && b >= 16 && b < 32 || a == 169 && b == 254 || a == 100 && b >= 64 && b < 128;
        }
        if (host.startsWith("[")) return host.equals("[::1]") || host.matches("\\[(f[cd][0-9a-f]{2}|fe[89ab][0-9a-f]):.*");
        return !host.isEmpty() && (!host.contains(".") || host.matches(".*\\.(local|lan|home\\.arpa|internal)"));
    }

    static boolean aceita(String origem) {
        return origem.startsWith("https://") || origem.startsWith("http://") && daCasa(host(origem));
    }

    /** esquema://nome[:porta] de um endereço inteiro, sem a porta de praxe; "" se não der. */
    static String origem(String url) {
        try {
            URI u = new URI(url);
            String e = u.getScheme().toLowerCase(java.util.Locale.ROOT);
            int p = u.getPort();
            if (u.getHost() == null || !e.equals("https") && !e.equals("http")) return "";
            return e + "://" + u.getHost().toLowerCase(java.util.Locale.ROOT) + (p < 0 || p == (e.equals("https") ? 443 : 80) ? "" : ":" + p);
        } catch (Exception e) {
            return "";
        }
    }
}
