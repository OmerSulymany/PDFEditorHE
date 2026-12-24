package il.co.omers.pdf;
import android.app.*;
import android.graphics.*;
import android.content.*;
import android.os.*;
import android.util.Log;
import java.io.*;
import java.util.*;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException;
import com.tom_roush.pdfbox.pdmodel.interactive.annotation.PDAnnotationLink;
import com.tom_roush.pdfbox.pdmodel.interactive.action.PDActionURI;
import com.tom_roush.pdfbox.pdmodel.font.PDType1Font;

public final class RuntimeTest extends Instrumentation {
    static void check(boolean ok,String name){
        if(!ok)throw new AssertionError(name);
        Log.i("MobileQA",name+" passed");
    }
    public void onCreate(Bundle b){super.onCreate(b);start();}
    private void screenshot(Main m, String label, android.view.View view) throws Exception {
        // Only for synthetic documents in a fresh test installation.
        waitForIdleSync();
        Bitmap[] snap=new Bitmap[1];
        runOnMainSync(()->{
            Bitmap b=Bitmap.createBitmap(view.getWidth(),view.getHeight(),Bitmap.Config.ARGB_8888);
            view.draw(new Canvas(b));snap[0]=b;
        });
        File dir=new File(m.getExternalFilesDir(null),"qa");
        dir.mkdirs();
        try(OutputStream stream=new FileOutputStream(new File(dir,label+".png"))){
            snap[0].compress(Bitmap.CompressFormat.PNG,100,stream);
        }
        snap[0].recycle();
    }
    @Override public void onStart(){
        Bundle result=new Bundle();
        try{
            Main m=(Main)startActivitySync(new Intent(getTargetContext(),Main.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            check(m.body!=null,"Home");\n            screenshot(m,"home",m.body);
            File f=m.temp(".pdf");
            Bitmap img=Kit.label("בדיקה",Color.BLUE,60,false);
            Bitmap solid=Bitmap.createBitmap(28,28,Bitmap.Config.ARGB_8888);solid.eraseColor(Color.RED);
            try(PDDocument d=new PDDocument()){
                for(int n=0;n<8;n++){
                    PDPage p=new PDPage(PDRectangle.A4);d.addPage(p);
                    p.setRotation((n%4)*90);
                    Kit.stamp(d,p,solid,new RectF(.2f,.2f,.4f,.4f));
                    Kit.stamp(d,p,img,new RectF(.1f,.75f,.6f,.9f));
                    if(n==0){
                        try(PDPageContentStream c=new PDPageContentStream(d,p,PDPageContentStream.AppendMode.APPEND,true,true)){
                            c.beginText();c.setFont(PDType1Font.HELVETICA,14);c.newLineAtOffset(55,490);c.showText("Test link www.example.org");c.endText();
                        }
                        PDAnnotationLink link=new PDAnnotationLink();PDActionURI a=new PDActionURI();a.setURI("https://example.org");link.setAction(a);
                        link.setRectangle(new PDRectangle(10,30,100,50));p.getAnnotations().add(link);
                    }
                }
                Kit.bookmark(d,2,"Example");d.save(f);
            }
            check(Kit.probe(f)==8,"PDF open");
            for(int n=0;n<4;n++){
                Bitmap b=Kit.render(f,n,560);int color=b.getPixel((int)(b.getWidth()*.3),(int)(b.getHeight()*.3));
                check(Color.red(color)>240&&Color.green(color)<60,"Stamp rotation "+n);
            }
            try(PDDocument d=Kit.load(f)){
                check(Kit.bookmarks(d).get(0).page==2,"Bookmarks");
                check(Kit.links(d,0).get(0).url.equals("https://example.org"),"URL annotation");
                Kit.Lines text=new Kit.Lines("Test");text.read(d,0);check(!text.hits.isEmpty(),"Search");
                Kit.Lines urls=new Kit.Lines(null);urls.read(d,0);check(!urls.hits.isEmpty(),"Plain URL");
            }
            check(Kit.qr("בדיקה").getWidth()==720,"Unicode QR");
            Sign.save(m,"QA_temp",img);check(Sign.read(m,"QA_temp").getWidth()==img.getWidth(),"Keystore signatures");
            Sign.vault(m).edit().remove("QA_temp").commit();
            File lock=m.temp(".pdf");
            try(PDDocument d=Kit.load(f)){Kit.protect(d,"sample-only");d.save(lock);}
            boolean blocked=false;
            try(PDDocument d=Kit.load(lock)){}catch(InvalidPasswordException e){blocked=true;}
            check(blocked,"Password required");
            try(PDDocument d=PDDocument.load(lock,"sample-only")){check(d.getNumberOfPages()==8,"Decrypt own file");}
            runOnMainSync(()->m.start(f,"Sample.pdf",8,true));
            for(int i=0;i<600&&m.busy;i++)SystemClock.sleep(200);
            check(m.view!=null&&m.view.image!=null,"Main page view");
            screenshot(m,"editor",m.body);
            Print pr=new Print(m);pr.mode=1;pr.rtl=true;
            runOnMainSync(pr::show);
            screenshot(m,"booklet",pr.settings.getWindow().getDecorView());
            runOnMainSync(()->pr.settings.dismiss());
            File booklet=pr.compose(false);check(Kit.probe(booklet)==4,"8 pages to 4 sides");
            Bitmap sample=Kit.render(booklet,0,840);
            check(sample.getWidth()>sample.getHeight()&&Color.green(sample.getPixel(135,189))<120,"Booklet front left placement");
            pr.pass=2;check(Kit.probe(pr.compose(false))==2,"Manual backs");
            pr.mode=3;pr.pass=0;pr.number=2;check(Kit.probe(pr.compose(false))==2,"4-up with Hebrew numbers");
            check(Kit.probe(pr.compose(true))==2,"Fold proof");
            try(PDDocument d=Kit.load(f)){Kit.contents(d);check(d.getNumberOfPages()==9&&Kit.links(d,0).get(0).page==3,"Linked contents");}
            runOnMainSync(()->m.applyStamp(img,new RectF(.2f,.3f,.5f,.4f)));
            for(int i=0;i<600&&m.busy;i++)SystemClock.sleep(200);
            check(m.undo.size()==1&&m.current!=f,"Edit and snapshot");
            runOnMainSync(()->m.history(m.undo,m.redo));for(int i=0;i<600&&m.busy;i++)SystemClock.sleep(200);
            check(m.current==f,"Undo");
            result.putString("result","PASS");finish(Activity.RESULT_OK,result);
        }catch(Throwable t){
            Log.e("MobileQA","Failed",t);result.putString("failure",Log.getStackTraceString(t));
            finish(Activity.RESULT_CANCELED,result);
        }
    }
}
