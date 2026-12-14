data readings;
  input station $ morning evening;
  datalines;
North 12 19
South . 15
East 16 .
West 14 17
;
run;

proc print data=readings;
  var station morning evening;
run;

proc means data=readings;
  var morning evening;
run;
