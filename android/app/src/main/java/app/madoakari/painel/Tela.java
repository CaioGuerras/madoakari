package app.madoakari.painel;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.ActivityManager;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.OnBackInvokedDispatcher;

import androidx.webkit.WebSettingsCompat;
import androidx.webkit.WebViewFeature;

import org.json.JSONObject;

/**
 * Uma janela só, com dois lados: a fachada (escolher o painel ou avisar que ele não respondeu) e o painel.
 * Cada lado tem o próprio WebView. O painel nunca enxerga a ponte com o aplicativo: ela só existe na fachada, que vem dentro do APK.
 */
public final class Tela extends Activity {
    private static final String TROCAR = "app.madoakari.painel.TROCAR";
    private static final int CEU = 0xff17264a;
    private FrameLayout raiz;
    private SharedPreferences guardado;
    private WebView fachada, painel;
    private String origem = "";      // do painel aberto
    private boolean pronto;          // o painel já apareceu
    private boolean caiu;            // o painel não carregou: a fachada está no lugar dele
    private final Runnable demorou = this::naoAbriu;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        guardado = getSharedPreferences("painel", MODE_PRIVATE);
        raiz = new FrameLayout(this);
        raiz.setBackgroundColor(CEU);
        setContentView(raiz);
        if (Build.VERSION.SDK_INT >= 30) {      // desenha por baixo das barras e devolve o espaço delas (e do teclado)
            getWindow().setDecorFitsSystemWindows(false);
            raiz.setOnApplyWindowInsetsListener((v, i) -> {
                Insets s = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                v.setPadding(s.left, s.top, s.right, s.bottom);
                return WindowInsets.CONSUMED;
            });
        }
        if (Build.VERSION.SDK_INT >= 33)
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, this::voltar);
        comecar(b == null && TROCAR.equals(getIntent().getAction()));      // com b, o Android só está refazendo a tela
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        if (TROCAR.equals(i.getAction())) mostrarFachada("escolher");
    }

    private void comecar(boolean trocar) {
        String o = guardado.getString("origem", "");
        if (trocar || !Endereco.aceita(o)) mostrarFachada("escolher");
        else abrirPainel(o, "");
    }

    // ---------- a fachada ----------

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    private void mostrarFachada(String estado) {
        tirar(fachada);
        if (painel != null) painel.setVisibility(View.INVISIBLE);
        fachada = novo();
        fachada.addJavascriptInterface(new Ponte(), "Casa");
        fachada.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return true;      // daqui não se navega para lugar nenhum
            }

            @Override
            public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
                recreate();
                return true;
            }
        });
        raiz.addView(fachada);
        fachada.loadUrl("file:///android_asset/abre.html#" + estado);
        fachada.requestFocus();
    }

    /** O que a fachada pode pedir. Os métodos chegam fora da linha da tela. */
    private final class Ponte {
        private Busca achado;
        private String convite = "";

        /** nome e endereço do painel de antes, para a tela de "não respondeu" e para poder desistir da troca */
        @JavascriptInterface
        public String antes() {
            try {
                String o = guardado.getString("origem", "");
                return new JSONObject().put("nome", guardado.getString("nome", "")).put("lugar", semEsquema(o)).toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void procurar(String texto) {
            new Thread(() -> {
                Endereco e = Endereco.de(texto);
                Busca b = Busca.faz(e);
                synchronized (this) {
                    achado = b.erro == null ? b : null;
                    convite = e.convite;
                }
                String r;
                try {
                    r = b.erro != null ? new JSONObject().put("erro", b.erro).toString()
                            : new JSONObject().put("nome", b.nome).put("lugar", semEsquema(b.origem)).toString();
                } catch (Exception x) {
                    r = "{}";
                }
                String js = "resposta(" + r + ")";
                runOnUiThread(() -> { if (fachada != null) fachada.evaluateJavascript(js, null); });
            }).start();
        }

        @JavascriptInterface
        public synchronized void abrir() {
            if (achado == null) return;
            Busca b = achado;
            String c = convite;
            guardado.edit().putString("origem", b.origem).putString("nome", b.nome).apply();
            runOnUiThread(() -> abrirPainel(b.origem, c));
        }

        /** tentar o de antes outra vez, ou desistir de trocar */
        @JavascriptInterface
        public void voltarAoDeAntes() {
            runOnUiThread(() -> {
                String o = guardado.getString("origem", "");
                if (!Endereco.aceita(o)) return;
                if (pronto && !caiu && o.equals(origem)) mostrarPainel();
                else abrirPainel(o, "");
            });
        }
    }

    private static String semEsquema(String origem) {
        return origem.startsWith("https://") ? origem.substring(8) : origem;
    }

    // ---------- o painel ----------

    @SuppressLint("SetJavaScriptEnabled")
    private void abrirPainel(String o, String convite) {
        tirar(painel);
        origem = o;
        pronto = caiu = false;
        painel = novo();
        WebSettings s = painel.getSettings();
        s.setDomStorageEnabled(true);
        s.setUserAgentString(s.getUserAgentString() + " MadoakariApp/" + versao());
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_AUTHENTICATION))
            WebSettingsCompat.setWebAuthenticationSupport(s, WebSettingsCompat.WEB_AUTHENTICATION_SUPPORT_FOR_APP);
        painel.setWebChromeClient(new WebChromeClient());
        painel.setWebViewClient(new Vigia());
        raiz.addView(painel, 0);      // por baixo da fachada, que só sai quando houver o que mostrar
        painel.loadUrl(o + "/" + (convite.isEmpty() ? "" : "#" + convite));
        raiz.removeCallbacks(demorou);
        raiz.postDelayed(demorou, 20000);
        String nome = guardado.getString("nome", "");
        if (!nome.isEmpty()) setTaskDescription(new ActivityManager.TaskDescription(nome));
    }

    private void mostrarPainel() {
        raiz.removeCallbacks(demorou);
        pronto = true;
        painel.setVisibility(View.VISIBLE);
        painel.requestFocus();
        tirar(fachada);
        fachada = null;
    }

    private void naoAbriu() {
        raiz.removeCallbacks(demorou);
        if (caiu || painel == null) return;
        caiu = true;
        painel.stopLoading();
        mostrarFachada("caiu");
    }

    private final class Vigia extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            if ("madoakari".equals(u.getScheme()) && "trocar".equals(u.getHost())) {
                mostrarFachada("escolher");
                return true;
            }
            if (Endereco.origem(u.toString()).equals(origem)) return false;
            if (r.isForMainFrame() && r.hasGesture() && ("https".equals(u.getScheme()) || "http".equals(u.getScheme()))) {
                try {      // link para fora abre no navegador da pessoa
                    startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException e) {
                    // sem navegador: não há onde abrir
                }
            }
            return true;
        }

        @Override
        public void onPageCommitVisible(WebView v, String url) {
            CookieManager.getInstance().flush();      // entrar recarrega a página: o login vai para o disco já, sem esperar o WebView
            if (v == painel && !caiu && !pronto) mostrarPainel();
        }

        @Override
        public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (v == painel && r.isForMainFrame()) naoAbriu();
        }

        @Override
        public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse q) {
            if (v == painel && r.isForMainFrame() && q.getStatusCode() >= 500) naoAbriu();      // 401 é a tela de login
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            recreate();
            return true;
        }
    }

    // ---------- comum ----------

    @SuppressLint("SetJavaScriptEnabled")
    private WebView novo() {
        WebView w = new WebView(this);
        w.setBackgroundColor(CEU);
        w.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = w.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        return w;
    }

    private void tirar(WebView w) {
        if (w == null) return;
        raiz.removeView(w);
        w.destroy();
    }

    private String versao() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception e) {
            return "0";
        }
    }

    private void voltar() {
        if (fachada != null && pronto && !caiu) mostrarPainel();      // desistiu de trocar
        else if (fachada == null && painel != null && painel.canGoBack()) painel.goBack();
        else moveTaskToBack(true);
    }

    @Override
    @SuppressWarnings("deprecation")
    @SuppressLint("GestureBackNavigation")
    public void onBackPressed() {      // até o Android 12; depois dele vale o registro feito em onCreate
        voltar();
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();      // o login já fica gravado se o Android fechar o aplicativo
    }

    @Override
    protected void onDestroy() {
        raiz.removeCallbacks(demorou);
        tirar(fachada);
        tirar(painel);
        fachada = painel = null;
        super.onDestroy();
    }
}
