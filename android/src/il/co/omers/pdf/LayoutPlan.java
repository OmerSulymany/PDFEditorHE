package il.co.omers.pdf;
import java.util.*;

/** Every row describes one physical side in left-to-right coordinates. */
final class LayoutPlan {
    static List<Integer> range(String value,int total,int parity,boolean reverse){
        String text=value.trim().replace('–','-').replace('־','-').replace(" ","");
        if(text.length()==0)text="1-"+total;
        List<Integer> pages=new ArrayList<>();
        for(String part:text.split(",",-1)){
            if(!part.matches("[0-9]{1,6}(-[0-9]{1,6})?"))throw new IllegalArgumentException("1-3, 5, 8");
            String[] pair=part.split("-");
            int first=Integer.parseInt(pair[0]),end=Integer.parseInt(pair[pair.length-1]);
            if(first<1||end>total||end<first)throw new IllegalArgumentException("1 – "+total);
            for(int n=first;n<=end;n++)if(parity==0||n%2==parity%2){
                if(pages.size()>20000)throw new IllegalArgumentException("Page limit");pages.add(n-1);
            }
        }
        if(reverse)Collections.reverse(pages);
        if(pages.isEmpty())throw new IllegalArgumentException("1 – "+total);
        return pages;
    }
    static List<int[]> book(List<Integer> input,boolean rtl,int group,int pass){
        ArrayList<int[]> result=new ArrayList<>();
        if(group==0)group=input.size();
        for(int start=0;start<input.size();start+=group){
            ArrayList<Integer> part=new ArrayList<>(input.subList(start,Math.min(start+group,input.size())));
            while(part.size()%4!=0)part.add(-1);
            for(int i=0;i<part.size()/4;i++){
                int lo=i*2,hi=part.size()-1-lo;
                int a=part.get(lo),b=part.get(hi),c=part.get(hi-1),d=part.get(lo+1);
                if(pass==0||pass==1)result.add(rtl?new int[]{a,b}:new int[]{b,a});
                if(pass!=1)result.add(rtl?new int[]{c,d}:new int[]{d,c});
            }
        }
        if(pass==3)Collections.reverse(result);
        return result;
    }
    static List<int[]> grid(List<Integer> pages,boolean rtl,int columns,int rows,boolean repeat){
        ArrayList<int[]> sides=new ArrayList<>();
        for(int j=0;j<pages.size();){
            int[] side=new int[columns*rows];Arrays.fill(side,-1);
            for(int k=0;k<side.length&&j<pages.size();k++){
                int i=rtl?k+columns-1-2*(k%columns):k;
                side[i]=pages.get(j);if(!repeat)j++;
            }
            if(repeat)j++;
            sides.add(side);
        }return sides;
    }
    static String hebrew(int n){
        if(n<=0||n>999)return ""+n;
        StringBuilder b=new StringBuilder();
        int[] values={400,300,200,100,90,80,70,60,50,40,30,20,10,9,8,7,6,5,4,3,2,1};
        String letters="תשרקצפעסנמלכיטחזוהדגבא";
        for(int i=0;i<values.length;i++){
            if(n==15||n==16){b.append(n==15?"טו":"טז");break;}
            while(n>=values[i]){b.append(letters.charAt(i));n-=values[i];}
        }
        if(b.length()>1)b.insert(b.length()-1,'״');else b.append('׳');return b.toString();
    }
}
