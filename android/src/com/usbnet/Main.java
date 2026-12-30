package com.usbnet;
import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.VpnService;
import android.os.*;
import android.text.*;
import android.text.style.ForegroundColorSpan;
import android.view.*;
import android.widget.*;

public class Main extends Activity {
    static final int FONDO = 0xff07131b, PANEL = 0xff14303a, CIAN = 0xff00d9ee,
        AMARILLO = 0xfffced0a, GRIS = 0xffa9c3cc, VERDE = 0xff3ddc97;
    private final Handler h = new Handler();
    private TextView estado;
    private Button boton;

    private final Runnable refrescar = new Runnable() {
        public void run() {
            int e = Vpn.estado;
            estado.setText(e == 2 ? "● CONECTADO" : e == 1 ? "● ESPERANDO LA PC..." : "● DESCONECTADO");
            estado.setTextColor(e == 2 ? VERDE : e == 1 ? AMARILLO : GRIS);
            boton.setText(e != 0 ? "DESCONECTAR" : "CONECTAR  →");
            h.postDelayed(this, 500);
        }
    };

    private int dp(int v) { return (int) (v * getResources().getDisplayMetrics().density); }

    private CharSequence marca(String a, String b) {
        SpannableString s = new SpannableString("[][" + a + "][][" + b + "][]");
        int i = 3 + a.length(), j = i + 4 + b.length();
        int[][] r = { {0, 3}, {i, i + 4}, {j, j + 3} };
        for (int[] x : r) s.setSpan(new ForegroundColorSpan(CIAN), x[0], x[1], 0);
        return s;
    }

    private TextView texto(LinearLayout l, CharSequence t, int tam, int color, int arriba) {
        TextView v = new TextView(this);
        v.setText(t);
        v.setTextSize(tam);
        v.setTextColor(color);
        v.setGravity(Gravity.CENTER);
        v.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(arriba);
        l.addView(v, p);
        return v;
    }

    private GradientDrawable fondo(int color) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(14));
        return g;
    }

    public void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().setStatusBarColor(FONDO);
        getWindow().setNavigationBarColor(FONDO);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        l.setGravity(Gravity.CENTER);
        l.setPadding(dp(24), dp(24), dp(24), dp(24));
        texto(l, marca("INTERNET", "USB"), 24, -1, 0);
        texto(l, TextUtils.concat("BY ", marca("BECKETT", "ELL")), 14, GRIS, 4);
        estado = texto(l, "", 20, GRIS, 32);
        estado.setBackground(fondo(PANEL));
        estado.setPadding(dp(16), dp(28), dp(16), dp(28));
        boton = new Button(this);
        boton.setTextColor(FONDO);
        boton.setTextSize(16);
        boton.setTypeface(Typeface.DEFAULT_BOLD);
        boton.setBackground(fondo(AMARILLO));
        boton.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (Vpn.estado != 0) {
                    startService(new Intent(Main.this, Vpn.class).setAction("stop"));
                    return;
                }
                Intent i = VpnService.prepare(Main.this);
                if (i != null) startActivityForResult(i, 1);
                else onActivityResult(1, RESULT_OK, null);
            }
        });
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, dp(56));
        p.topMargin = dp(16);
        l.addView(boton, p);
        Button ajustes = new Button(this);
        ajustes.setText("BLOQUEAR DATOS (AJUSTES VPN)");
        ajustes.setTextColor(CIAN);
        ajustes.setBackground(fondo(PANEL));
        ajustes.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                try { startActivity(new Intent("android.settings.VPN_SETTINGS")); }
                catch (Exception e) { Toast.makeText(Main.this, "Abre Ajustes y busca VPN", Toast.LENGTH_SHORT).show(); }
            }
        });
        LinearLayout.LayoutParams q = new LinearLayout.LayoutParams(-1, dp(52));
        q.topMargin = dp(12);
        l.addView(ajustes, q);
        texto(l, "Conecta el cable USB, pulsa INICIAR en la PC y después CONECTAR", 13, GRIS, 24);
        ScrollView s = new ScrollView(this);
        s.setFillViewport(true);
        s.setBackgroundColor(FONDO);
        s.addView(l);
        setContentView(s);
    }
    protected void onResume() { super.onResume(); h.post(refrescar); }
    protected void onPause() { super.onPause(); h.removeCallbacks(refrescar); }
    protected void onActivityResult(int req, int res, Intent data) {
        if (res == RESULT_OK) startService(new Intent(this, Vpn.class));
    }
}
