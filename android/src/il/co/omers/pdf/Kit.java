package il.co.omers.pdf;

import android.graphics.*;
import android.graphics.pdf.PdfRenderer;
import android.os.ParcelFileDescriptor;
import android.text.*;
import android.util.Patterns;
import java.io.*;
import java.util.*;
import java.util.regex.*;
import java.util.zip.*;
import com.tom_roush.pdfbox.io.MemoryUsageSetting;
import com.tom_roush.pdfbox.pdmodel.*;
import com.tom_roush.pdfbox.pdmodel.common.PDRectangle;
import com.tom_roush.pdfbox.pdmodel.graphics.image.*;
import com.tom_roush.pdfbox.pdmodel.interactive.action.*;
import com.tom_roush.pdfbox.pdmodel.interactive.annotation.*;
import com.tom_roush.pdfbox.pdmodel.interactive.documentnavigation.destination.*;
import com.tom_roush.pdfbox.pdmodel.interactive.documentnavigation.outline.*;
import com.tom_roush.pdfbox.pdmodel.encryption.*;
import com.tom_roush.pdfbox.text.*;
import com.google.zxing.*;
import com.google.zxing.common.BitMatrix;
import static com.tom_roush.pdfbox.pdmodel.PDPageContentStream.AppendMode.APPEND;

final class Kit {
    static PDDocument load(File f) throws IOException {
        return PDDocument.load(f, MemoryUsageSetting.setupMixed(24L<<20));
    }
    static void copy(InputStream in, OutputStream out) throws IOException {
        if(in==null||out==null) throw new IOException("Missing stream");
        byte[] buf=new byte[65536]; int n;
        while((n=in.read(buf))!=-1) out.write(buf,0,n);
    }
    static int probe(File file) throws IOException {
        try(PdfRenderer r=new PdfRenderer(ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY))){
            if(r.getPageCount()<1)throw new IOException("Empty PDF");
            return r.getPageCount();
        }
    }
    static Bitmap render(File f,int page,int edge) throws IOException {
        try(PdfRenderer r=new PdfRenderer(ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY));
            PdfRenderer.Page p=r.openPage(page)){
            float s=(float)edge/Math.max(p.getWidth(),p.getHeight());
            Bitmap b=Bitmap.createBitmap(Math.max(1,Math.round(p.getWidth()*s)),Math.max(1,Math.round(p.getHeight()*s)),Bitmap.Config.ARGB_8888);
            b.eraseColor(Color.WHITE);
            p.render(b,null,null,PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
            return b;
        }
    }
    static void protect(PDDocument d,String pwd) throws Exception {
        if(!pwd.isEmpty()){
            StandardProtectionPolicy p=new StandardProtectionPolicy(pwd,pwd,new AccessPermission());
            p.setEncryptionKeyLength(256);
            d.protect(p);
        }
    }
    // Map a point in the upright, visible crop (origin bottom-left) back to PDF space.
    static class Box {
        float w,h,a=1,b,c,d=1,x,y;
        Box(PDPage p){
            PDRectangle r=p.getCropBox();
            w=r.getWidth();h=r.getHeight();x=r.getLowerLeftX();y=r.getLowerLeftY();
            switch(p.getRotation()){
                case 90: a=d=0;b=1;c=-1;x+=w;swap();break;
                case 180: a=d=-1;x+=w;y+=h;break;
                case 270:a=d=0;b=-1;c=1;y+=h;swap();break;
            }
        }
        void swap(){float v=w;w=h;h=v;}
        com.tom_roush.pdfbox.util.Matrix transform(float left,float bottom,float width,float height){
            return new com.tom_roush.pdfbox.util.Matrix(a*width,b*width,c*height,d*height,x+a*left+c*bottom,y+b*left+d*bottom);
        }
        RectF link(PDRectangle r){
            float u=r.getLowerLeftX()-x,v=r.getLowerLeftY()-y,s=r.getUpperRightX()-x,t=r.getUpperRightY()-y;
            RectF f=new RectF((a*u+b*v)/w,1-(c*u+d*v)/h,(a*s+b*t)/w,1-(c*s+d*t)/h);
            f.sort();return f;
        }
    }
    static void stamp(PDDocument doc,PDPage page,Bitmap image,RectF area) throws Exception {
        Box k=new Box(page);
        try(PDPageContentStream stream=new PDPageContentStream(doc,page,APPEND,true,true)){
            stream.drawImage(LosslessFactory.createFromImage(doc,image),
                k.transform(area.left*k.w,(1-area.bottom)*k.h,area.width()*k.w,area.height()*k.h));
        }
    }
    static void imagePage(PDDocument doc,Bitmap b,float w,float h,float quality)throws Exception{
        PDPage p=new PDPage(new PDRectangle(w,h));
        doc.addPage(p);
        float s=Math.min(w/b.getWidth(),h/b.getHeight());
        float iw=s*b.getWidth(),ih=s*b.getHeight();
        try(PDPageContentStream c=new PDPageContentStream(doc,p)){
            c.drawImage(JPEGFactory.createFromImage(doc,b,quality),(w-iw)/2,(h-ih)/2,iw,ih);
        }
    }
    static Bitmap label(String value,int color,int size,boolean bg){
        TextPaint p=new TextPaint(Paint.ANTI_ALIAS_FLAG);
        p.setTextSize(size);p.setColor(color);p.setTypeface(Typeface.create("sans-serif-medium",0));
        int w=Math.min(1700,Math.max(32,(int)Layout.getDesiredWidth(value,p)+12));
        StaticLayout layout=StaticLayout.Builder.obtain(value,0,value.length(),p,w).setAlignment(Layout.Alignment.ALIGN_NORMAL).build();
        if(layout.getHeight()>3500)throw new IllegalArgumentException("Text too long");
        Bitmap b=Bitmap.createBitmap(w+12,layout.getHeight()+10,Bitmap.Config.ARGB_8888);
        if(bg)b.eraseColor(Color.WHITE);
        Canvas c=new Canvas(b);c.translate(6,5);layout.draw(c);return b;
    }
    static Bitmap qr(String msg) throws Exception {
        Map<EncodeHintType,Object> opts=new HashMap<>();
        opts.put(EncodeHintType.CHARACTER_SET,"UTF-8");opts.put(EncodeHintType.MARGIN,4);
        BitMatrix m=new MultiFormatWriter().encode(msg,BarcodeFormat.QR_CODE,720,720,opts);
        int[] px=new int[720*720];
        for(int j=0;j<720;j++)for(int i=0;i<720;i++)px[720*j+i]=m.get(i,j)?Color.BLACK:Color.WHITE;
        return Bitmap.createBitmap(px,720,720,Bitmap.Config.ARGB_8888);
    }
    static class Hit {
        RectF rect;String url;int page;String text;
        Hit(RectF r,int n,String s){rect=r;page=n;url=s;}
        Hit(int n,String s){page=n;text=s;}
    }
    static ArrayList<Hit> links(PDDocument doc,int index)throws IOException{
        ArrayList<Hit> res=new ArrayList<>();
        PDPage p=doc.getPage(index);Box k=new Box(p);
        for(PDAnnotation ann:p.getAnnotations())if(ann instanceof PDAnnotationLink && ann.getRectangle()!=null){
            PDAnnotationLink a=(PDAnnotationLink)ann;
            try{
                PDAction act=a.getAction();
                RectF r=k.link(a.getRectangle());
                if(act instanceof PDActionURI)res.add(new Hit(r,-1,((PDActionURI)act).getURI()));
                else {
                    PDDestination dst=act instanceof PDActionGoTo?((PDActionGoTo)act).getDestination():a.getDestination();
                    if(dst instanceof PDNamedDestination)dst=doc.getDocumentCatalog().findNamedDestinationPage((PDNamedDestination)dst);
                    if(dst instanceof PDPageDestination){
                        int n=((PDPageDestination)dst).retrievePageNumber();
                        if(n>=0&&n<doc.getNumberOfPages())res.add(new Hit(r,n,null));
                    }
                }
            }catch(Exception ignored){}
        }
        return res;
    }
    static class Lines extends PDFTextStripper {
        ArrayList<Hit> hits=new ArrayList<>(); String term;Box box;int number;
        Lines(String term) throws IOException{this.term=term;setSortByPosition(true);}
        String read(PDDocument doc,int n)throws IOException{
            number=n;box=new Box(doc.getPage(n));setStartPage(n+1);setEndPage(n+1);
            return getText(doc);
        }
        @Override protected void writeString(String str,List<TextPosition> pos)throws IOException{
            super.writeString(str,pos);
            if(pos.isEmpty())return;
            StringBuilder raw=new StringBuilder();ArrayList<TextPosition> chars=new ArrayList<>();
            for(TextPosition t:pos){String u=t.getUnicode();if(u==null)continue;raw.append(u);for(int i=0;i<u.length();i++)chars.add(t);}
            Matcher m=(term==null?Pattern.compile("(?i)(?:https?://|www\\.)[^\\s<>]+|[A-Z0-9._+%-]+@[A-Z0-9.-]+\\.[A-Z]{2,}"):
                Pattern.compile(Pattern.quote(term)+"|"+Pattern.quote(new StringBuilder(term).reverse().toString()),Pattern.CASE_INSENSITIVE|Pattern.UNICODE_CASE)).matcher(raw);
            while(m.find()&&hits.size()<1500){
                RectF r=new RectF();
                for(int i=m.start();i<m.end();i++){
                    TextPosition t=chars.get(i);float x=t.getX(),y=t.getY(),w=Math.max(t.getWidth(),1),h=Math.max(t.getHeight(),3);
                    r.union(x/box.w,(y-h*1.2f)/box.h,(x+w)/box.w,(y+h*.22f)/box.h);
                }
                if(term==null){
                    String u=m.group().replaceAll("[.,;)]+$","");
                    if(u.startsWith("www."))u="https://"+u;
                    else if(!u.contains("://")&&u.contains("@"))u="mailto:"+u;
                    hits.add(new Hit(r,-1,u));
                }else {Hit hit=new Hit(number,str);hit.rect=r;hits.add(hit);}
            }
        }
    }
    static void bookmark(PDDocument d,int n,String name){
        PDDocumentOutline o=d.getDocumentCatalog().getDocumentOutline();
        if(o==null){o=new PDDocumentOutline();d.getDocumentCatalog().setDocumentOutline(o);}
        PDOutlineItem item=new PDOutlineItem();item.setTitle(name);item.setDestination(d.getPage(n));o.addLast(item);
    }
    static ArrayList<Hit> bookmarks(PDDocument d)throws IOException{
        ArrayList<Hit> list=new ArrayList<>();
        walk(d,d.getDocumentCatalog().getDocumentOutline(),list,new HashSet<>(),0);return list;
    }
    static void walk(PDDocument d,PDOutlineNode parent,List<Hit> items,Set<Object> seen,int depth)throws IOException{
        if(parent==null||depth>24)return;
        for(PDOutlineItem i=parent.getFirstChild();i!=null&&seen.size()<4000&&seen.add(i.getCOSObject());i=i.getNextSibling()){
            PDPage p=i.findDestinationPage(d);
            if(p!=null){int n=d.getPages().indexOf(p);if(n>=0)items.add(new Hit(n,i.getTitle()));}
            walk(d,i,items,seen,depth+1);
        }
    }
    static void contents(PDDocument doc)throws Exception{
        ArrayList<Hit> marks=bookmarks(doc);
        if(marks.isEmpty())throw new IOException("יש להוסיף סימניות תחילה");
        ArrayList<PDPage> targets=new ArrayList<>();for(Hit h:marks)targets.add(doc.getPage(h.page));
        int extra=(marks.size()+21)/22;
        for(int n=0;n<extra;n++){
            PDPage p=new PDPage(PDRectangle.A4);doc.getPages().insertBefore(p,doc.getPage(n));
            stamp(doc,p,label("תוכן עניינים",0xff163452,66,false),new RectF(.6f,.055f,.91f,.098f));
            for(int i=n*22;i<Math.min((n+1)*22,marks.size());i++){
                Hit h=marks.get(i);float y=.145f+(i%22)*.036f;
                Bitmap text=label(h.text+"   ·   "+(h.page+1+extra),0xff1258a7,42,false);
                float w=Math.min(.82f,.032f*text.getWidth()/text.getHeight());
                stamp(doc,p,text,new RectF(.91f-w,y,.91f,y+.024f));
                PDAnnotationLink link=new PDAnnotationLink();link.setRectangle(new PDRectangle(50,(1-y-.027f)*842,495,24));
                PDPageFitDestination dest=new PDPageFitDestination();dest.setPage(targets.get(i));link.setDestination(dest);
                p.getAnnotations().add(link);
            }
        }
    }
}
