package il.co.omers.pdf;
import android.graphics.*;
import android.net.Uri;
import android.widget.*;
import android.view.*;
import java.io.*;
import java.util.*;
import java.util.zip.*;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.graphics.*;
import com.tom_roush.pdfbox.pdmodel.graphics.image.*;
import com.tom_roush.pdfbox.pdmodel.graphics.form.*;
import com.tom_roush.pdfbox.cos.*;
import com.tom_roush.pdfbox.text.PDFTextStripper;
import com.tom_roush.pdfbox.multipdf.Splitter;
import static il.co.omers.pdf.Main.*;

final class Tools {
    final Main m;
    Tools(Main a){m=a;}
    String s(String h,String e){return m.s(h,e);}
    void menu(){
        m.list(s("כלים וייצוא","Tools & export"),new String[]{
            s("יצירת קוד QR","Create QR code"),s("ייצוא טקסט ל־Word","Text to Word"),s("ייצוא טקסט","Export text"),
            s("העמוד כתמונה","Page to PNG"),s("כל העמודים כתמונות","All pages to PNG"),
            s("חילוץ תמונות מוטמעות","Extract images"),s("קישורים בעמוד","Page links"),
            s("הקטנת קובץ","Compress PDF"),s("השוואה מול PDF אחר","Compare versions"),
            s("איתור עמודים זהים","Detect duplicates"),s("יצירת עותק משוחזר","Rewrite PDF"),
            s("העתקת טקסט העמוד","Copy page text"),s("אזור מהעמוד","Page region"),
            s("שיתוף PDF","Share PDF"),s("נעילה בסיסמה ועוד","Password and more")},i->{
                switch(i){
                    case 0:m.qr();break;case 1:words(true);break;case 2:words(false);break;
                    case 3:png(m.view.image,m.base()+"-"+(m.index+1)+".png");break;
                    case 4:case 5:allImages(i==5);break;case 6:links();break;case 7:compress();break;
                    case 8:m.pick(COMPARE);break;case 9:duplicates();break;
                    case 10:pdf("-rebuilt",()->{File f=m.temp(".pdf");try(PDDocument d=Kit.load(m.current)){d.save(f);}return f;});break;
                    case 11:m.job(()->{try(PDDocument d=Kit.load(m.current)){PDFTextStripper t=new PDFTextStripper();t.setStartPage(m.index+1);t.setEndPage(m.index+1);return t.getText(d);}},m::copyText);break;
                    case 12:m.view.mode=7;m.bottom.removeAllViews();m.action(s("ביטול","Cancel"),m::toolsBar);m.toast(s("גרור מלבן על העמוד","Drag a rectangle"));break;
                    case 13:m.savePdf(true);break;case 14:m.menu();break;
                }
            });
    }
    void pdf(String suffix,Work<File> fn){m.job(()->{File f=fn.call();Kit.probe(f);return f;},f->m.output(f,"application/pdf",m.base()+suffix+".pdf",false));}
    void extract(){
        m.prompt(s("מספרי עמודים, למשל 1-3, 7","Pages, e.g. 1-3, 7"),""+(m.index+1),false,r->pdf("-pages",()->{
            List<Integer> keep=LayoutPlan.range(r,m.total,0,false);
            try(PDDocument original=Kit.load(m.current);PDDocument d=new PDDocument()){
                for(int n:keep){PDPage src=original.getPage(n);PDPage p=d.importPage(src);p.setResources(src.getResources());p.setAnnotations(new ArrayList<>());}
                File f=m.temp(".pdf");d.save(f);return f;
            }
        }));
    }
    void png(Bitmap b,String name){
        m.job(()->{File f=m.temp(".png");try(OutputStream out=new FileOutputStream(f)){if(!b.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException();}return f;},
           f->m.output(f,"image/png",name,false));
    }
    void region(RectF r){
        Bitmap a=m.view.image;int w=a.getWidth(),h=a.getHeight();
        Bitmap crop=Bitmap.createBitmap(a,(int)(r.left*w),(int)(r.top*h),Math.max(1,(int)(r.width()*w)),Math.max(1,(int)(r.height()*h)));
        m.list(s("אזור נבחר","Selection"),new String[]{"PNG","PDF",s("הדפסת אזור","Print region")},i->{
            if(i==0)png(crop,m.base()+"-crop.png");
            else{
                Work<File> fn=()->{File f=m.temp(".pdf");try(PDDocument d=new PDDocument()){Kit.imagePage(d,crop,595,842,.96f);d.save(f);}return f;};
                if(i==1)pdf("-crop",fn);else m.job(fn,f->new Print(m).preview(f,false,false));
            }
        });
    }
    static void entry(ZipOutputStream zip,String name,String text)throws Exception{
        zip.putNextEntry(new ZipEntry(name));zip.write(text.getBytes("UTF-8"));zip.closeEntry();
    }
    void words(boolean docx){
        m.toast(s("החילוץ מתבסס על שכבת טקסט קיימת. עיצוב מקורי וסריקות אינם מומרים.","Uses existing text only. Layout and scans are not converted."));
        m.job(()->{
            File f=m.temp(docx?".docx":".txt");
            try(PDDocument d=Kit.load(m.current);OutputStream stream=new FileOutputStream(f)){
                PDFTextStripper stripper=new PDFTextStripper();stripper.setSortByPosition(true);
                String t=stripper.getText(d);if(t.trim().isEmpty())throw new IOException(s("לא נמצאה שכבת טקסט","No text layer"));
                if(!docx)stream.write(t.getBytes("UTF-8"));
                else try(ZipOutputStream zip=new ZipOutputStream(stream)){
                    entry(zip,"[Content_Types].xml","<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"><Default Extension=\"rels\" ContentType=\"application/vnd.openxmlformats-package.relationships+xml\"/><Override PartName=\"/word/document.xml\" ContentType=\"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml\"/></Types>");
                    entry(zip,"_rels/.rels","<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\"><Relationship Id=\"rId1\" Type=\"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument\" Target=\"word/document.xml\"/></Relationships>");
                    zip.putNextEntry(new ZipEntry("word/document.xml"));Writer w=new OutputStreamWriter(zip,"UTF-8");
                    w.write("<w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\"><w:body>");
                    for(String line:t.split("\\r?\\n")){
                        boolean rtl=android.text.TextDirectionHeuristics.FIRSTSTRONG_LTR.isRtl(line,0,line.length());
                        w.write("<w:p>"+(rtl?"<w:pPr><w:bidi/></w:pPr>":"")+"<w:r><w:t xml:space=\"preserve\">"+android.text.TextUtils.htmlEncode(line.replaceAll("[\\p{Cntrl}&&[^\\t]]",""))+"</w:t></w:r></w:p>");
                    }
                    w.write("</w:body></w:document>");w.flush();zip.closeEntry();
                }
            }
            return f;
        },f->m.output(f,docx?"application/vnd.openxmlformats-officedocument.wordprocessingml.document":"text/plain",m.base()+(docx?".docx":".txt"),false));
    }
    int imageCount;
    void archive(ZipOutputStream out,Bitmap b)throws Exception{
        out.putNextEntry(new ZipEntry(String.format(Locale.US,"%04d.png",++imageCount)));
        if(!b.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException();out.closeEntry();
    }
    void images(PDResources r,Set<Object> visited,ZipOutputStream out,int depth)throws Exception{
        if(r==null||depth>16)return;
        for(COSName n:r.getXObjectNames()){
            PDXObject obj=r.getXObject(n);if(obj==null||!visited.add(obj.getCOSObject()))continue;
            if(obj instanceof PDImageXObject){
                PDImageXObject im=(PDImageXObject)obj;
                if((long)im.getWidth()*im.getHeight()>18000000)throw new IOException("Image too large");
                Bitmap b=im.getImage();if(b!=null)archive(out,b);
            }else if(obj instanceof PDFormXObject)images(((PDFormXObject)obj).getResources(),visited,out,depth+1);
        }
    }
    void allImages(boolean embedded){
        m.job(()->{
            File f=m.temp(".zip");imageCount=0;
            try(ZipOutputStream z=new ZipOutputStream(new FileOutputStream(f))){
                if(embedded)try(PDDocument doc=Kit.load(m.current)){Set<Object> seen=new HashSet<>();for(PDPage p:doc.getPages())images(p.getResources(),seen,z,0);}
                else for(int n=0;n<m.total;n++){Bitmap b=Kit.render(m.current,n,2048);archive(z,b);b.recycle();}
                if(imageCount==0)throw new IOException(s("לא נמצאו תמונות","No embedded images"));
            }return f;
        },f->m.output(f,"application/zip",m.base()+"-images.zip",false));
    }
    void links(){
        ArrayList<Kit.Hit> items=new ArrayList<>();HashSet<String> values=new HashSet<>();ArrayList<String> names=new ArrayList<>();
        for(Kit.Hit h:m.view.links){String label=h.url==null?s("עמוד ","Page ")+(h.page+1):h.url;if(values.add(label)){names.add(label);items.add(h);}}
        if(names.isEmpty()){m.toast(s("אין קישורים בעמוד","No links on this page"));return;}
        m.list(s("קישורים","Links"),names.toArray(new String[0]),i->{Kit.Hit h=items.get(i);if(h.url==null)m.follow(h);else m.list(h.url,new String[]{s("פתיחה","Open"),s("העתקה","Copy")},n->{if(n==0)m.follow(h);else m.copyText(h.url);});});
    }
    void compress(){
        m.list(s("עותק כתמונות • טקסט וקישורים לא יישמרו כשכבות","Image-only copy • removes searchable text and links"),
            new String[]{s("איכות גבוהה","High quality"),s("מאוזן","Balanced"),s("גודל קטן","Small")},c->{
            m.job(()->{File f=m.temp(".pdf");try(PDDocument d=new PDDocument();PDDocument src=Kit.load(m.current)){
                for(int i=0;i<m.total;i++){Bitmap b=Kit.render(m.current,i,new int[]{2100,1500,960}[c]);Kit.Box box=new Kit.Box(src.getPage(i));
                    Kit.imagePage(d,b,box.w,box.h,new float[]{.9f,.72f,.5f}[c]);b.recycle();}
                d.save(f);
            }return f;},f->m.confirm(s("גודל לפני ואחרי בק״ב","Size before and after (KB)")+"\n"+(m.current.length()/1024)+" → "+(f.length()/1024),()->m.output(f,"application/pdf",m.base()+"-compact.pdf",false)));
        });
    }
    String hash(File f,int n)throws Exception{
        Bitmap b=Kit.render(f,n,512);int w=b.getWidth(),h=b.getHeight();
        java.security.MessageDigest sha=java.security.MessageDigest.getInstance("SHA-256");
        java.nio.ByteBuffer buf=java.nio.ByteBuffer.allocate(b.getByteCount());b.copyPixelsToBuffer(buf);b.recycle();
        return w+"x"+h+Arrays.toString(sha.digest(buf.array()));
    }
    void duplicates(){
        m.job(()->{
            Map<String,Integer> seen=new HashMap<>();ArrayList<Kit.Hit> items=new ArrayList<>();
            for(int n=0;n<m.total;n++){String sig=hash(m.current,n);Integer old=seen.get(sig);
                if(old!=null)items.add(new Kit.Hit(n,(old+1)+"  =  "+(n+1)));else seen.put(sig,n);}
            return items;
        },a->results(a,s("עמודים שנראים זהים","Visually matching pages")));
    }
    void compare(Uri uri){
        m.job(()->{
            File other=m.read(uri);int pages=Kit.probe(other);
            ArrayList<Kit.Hit> items=new ArrayList<>();
            for(int n=0;n<Math.max(pages,m.total);n++){
                if(n>=m.total||n>=pages||!hash(other,n).equals(hash(m.current,n)))
                    items.add(new Kit.Hit(n,s("עמוד ","Page ")+(n+1)+(n>=m.total?s(" • רק בקובץ השני"," • second only"):n>=pages?s(" • רק בראשון"," • first only"):s(" • שונה"," • changed"))));
            }
            other.delete();return items;
        },a->results(a,s("הבדלים חזותיים","Visual differences")));
    }
    void results(ArrayList<Kit.Hit> hits,String title){
        if(hits.isEmpty()){m.toast(s("לא נמצאו התאמות בבדיקה החזותית","No results in visual comparison"));return;}
        String[] options=new String[hits.size()];for(int i=0;i<options.length;i++)options[i]=hits.get(i).text;
        m.list(title+" · 512px",options,i->{if(hits.get(i).page<m.total)m.go(hits.get(i).page);});
    }
}
