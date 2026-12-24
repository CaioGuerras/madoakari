package app.madoakari.painel;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;

import javax.net.ssl.SSLException;

/** Pergunta a um endereço se ele é um Madoakari. Lê só o cartão de visita do painel, que abre sem login e não tem dado de ninguém. */
final class Busca {
    final String origem, nome, erro;

    private Busca(String origem, String nome, String erro) {
        this.origem = origem;
        this.nome = nome;
        this.erro = erro;
    }

    static Busca faz(Endereco e) {
        if (e.origens.isEmpty()) return falhou("Isso não parece um endereço. Ele costuma ser assim: painel.exemplo.com");
        Busca r = null;
        for (String o : e.origens) {
            Busca b = uma(o);
            if (b.erro == null) return b;
            if (r == null || !b.erro.equals(MUDO)) r = b;      // o erro que diz mais fica
        }
        return r;
    }

    private static final String MUDO = "Esse endereço não respondeu. Confira se falta uma letra e se o servidor está ligado.";

    private static Busca falhou(String erro) {
        return new Busca(null, null, erro);
    }

    private static Busca uma(String origem) {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(origem + "/app.webmanifest").openConnection();
            c.setConnectTimeout(8000);
            c.setReadTimeout(8000);
            c.setUseCaches(false);
            int codigo = c.getResponseCode();
            if (codigo >= 500) return falhou("O endereço existe, mas o painel está desligado agora. Tente de novo daqui a pouco.");
            if (codigo != 200) return falhou(OUTRO);
            JSONObject j = new JSONObject(le(c.getInputStream()));
            if (!j.has("madoakari") && !"Quem está assistindo agora.".equals(j.optString("description"))) return falhou(OUTRO);
            String fim = Endereco.origem(c.getURL().toString());      // o endereço pode ter mandado para outro
            if (!Endereco.aceita(fim)) return falhou("Fora da rede de casa, o painel precisa abrir com https. Peça o endereço certo a quem cuida do servidor.");
            String nome = j.optString("name").trim();
            return new Busca(fim, nome.isEmpty() ? "Madoakari" : nome.substring(0, Math.min(nome.length(), 60)), null);
        } catch (JSONException e) {
            return falhou(OUTRO);
        } catch (SSLException e) {
            return falhou("O cadeado de segurança desse endereço não confere. Peça o endereço certo a quem cuida do servidor.");
        } catch (IOException | RuntimeException e) {
            return falhou(MUDO);
        } finally {
            if (c != null) c.disconnect();
        }
    }

    private static final String OUTRO = "Esse endereço respondeu, mas não é um Madoakari. Confira com quem cuida do servidor.";

    private static String le(InputStream de) throws IOException {
        try (InputStream i = de) {
            ByteArrayOutputStream o = new ByteArrayOutputStream();
            byte[] b = new byte[4096];
            for (int n; (n = i.read(b)) > 0; ) {
                o.write(b, 0, n);
                if (o.size() > 65536) throw new IOException("grande demais");
            }
            return new String(o.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
