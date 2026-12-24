package il.co.omers.pdf;
import android.content.*;
import android.graphics.*;
import android.security.keystore.*;
import android.util.Base64;
import android.view.*;
import java.io.*;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import java.util.*;

final class Sign extends View {
    private final Paint pen=new Paint(3);
    private final ArrayList<Path> paths=new ArrayList<>();
    Sign(Context context,int color){
        super(context);setBackgroundColor(Color.WHITE);pen.setColor(color);
        pen.setStyle(Paint.Style.STROKE);pen.setStrokeCap(Paint.Cap.ROUND);pen.setStrokeJoin(Paint.Join.ROUND);
        pen.setStrokeWidth(2.4f*getResources().getDisplayMetrics().density);
        setContentDescription("חתימה בכתב יד");
    }
    void undo(){if(!paths.isEmpty())paths.remove(paths.size()-1);invalidate();}
    void clear(){paths.clear();invalidate();}
    protected void onDraw(Canvas c){for(Path p:paths)c.drawPath(p,pen);}
    public boolean onTouchEvent(MotionEvent e){
        int action=e.getActionMasked();
        if(action==MotionEvent.ACTION_DOWN){
            getParent().requestDisallowInterceptTouchEvent(true);
            Path p=new Path();p.moveTo(e.getX(),e.getY());p.rLineTo(.01f,0);paths.add(p);
        }else if(!paths.isEmpty()){
            Path p=paths.get(paths.size()-1);
            for(int i=0;i<e.getHistorySize();i++)p.lineTo(e.getHistoricalX(i),e.getHistoricalY(i));
            p.lineTo(e.getX(),e.getY());
        }
        invalidate();return true;
    }
    Bitmap ink(){
        if(paths.isEmpty()||getWidth()==0)return null;
        Bitmap b=Bitmap.createBitmap(getWidth()*2,getHeight()*2,Bitmap.Config.ARGB_8888);
        Canvas c=new Canvas(b);c.scale(2,2);onDraw(c);return trim(b,false);
    }
    static Bitmap trim(Bitmap src,boolean remove){
        int w=src.getWidth(),h=src.getHeight(),l=w,t=h,r=0,b=0;
        int[] px=new int[w*h];src.getPixels(px,0,w,0,0,w,h);
        for(int i=0;i<px.length;i++){
            int color=px[i];
            if(remove&&Color.red(color)>217&&Color.green(color)>217&&Color.blue(color)>217)px[i]=0;
            if(Color.alpha(px[i])<12)continue;
            int x=i%w,y=i/w;l=Math.min(l,x);r=Math.max(r,x);t=Math.min(t,y);b=Math.max(b,y);
        }
        if(l>r||t>b)return null;
        return Bitmap.createBitmap(px,t*w+l,w,r-l+1,b-t+1,Bitmap.Config.ARGB_8888);
    }
    private static SecretKey key(boolean create)throws Exception{
        String alias="local.signature.v1";
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");ks.load(null);
        if(ks.containsAlias(alias))return (SecretKey)ks.getKey(alias,null);
        if(!create)throw new IOException("Missing signing image key");
        KeyGenerator gen=KeyGenerator.getInstance("AES","AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(alias,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());
        return gen.generateKey();
    }
    static SharedPreferences vault(Context c){return c.getSharedPreferences("ink",Context.MODE_PRIVATE);}
    static void save(Context ctx,String name,Bitmap bmp)throws Exception{
        ByteArrayOutputStream png=new ByteArrayOutputStream();
        bmp.compress(Bitmap.CompressFormat.PNG,100,png);
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,key(true));
        c.updateAAD(name.getBytes("UTF-8"));
        String value=Base64.encodeToString(c.getIV(),Base64.NO_WRAP)+"."+Base64.encodeToString(c.doFinal(png.toByteArray()),Base64.NO_WRAP);
        if(!vault(ctx).edit().putString(name,value).commit())throw new IOException();
    }
    static Bitmap read(Context ctx,String name)throws Exception{
        String[] data=vault(ctx).getString(name,"").split("\\.");
        Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(data[0],0)));
        c.updateAAD(name.getBytes("UTF-8"));
        byte[] bytes=c.doFinal(Base64.decode(data[1],0));return BitmapFactory.decodeByteArray(bytes,0,bytes.length);
    }
}
