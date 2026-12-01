/*===========================================================================*
 *                                                                           *
 *  lrcodep.h   Declarations shared by lrcode.c and lrhdlr.c                 *
 *                                                                           *
 *  FSM Code Generator.  Copyright (c) 1991-97 iMatix.                       *
 *  Licensed under the GNU General Public License v2 or the MPL v2; see      *
 *  copying and README.md.                                                   *
 *===========================================================================*/

#ifndef _LRCODEP_INCLUDED
#define _LRCODEP_INCLUDED

typedef struct ROWT_tag {
    char   symbol [LINE_MAX + 1];       /*  Contents of row part             */
    long   tally;                       /*  Number of items in row part      */
    struct ROWT_tag
           *next;                       /*  Next row part, if any            */
} ROWT;

typedef struct DO_BLOCK_tag {
    long   start_pos;                   /*  Position of line after :do       */
    long   end_pos;                     /*  Position of line after :enddo    */
    function
           handler;                     /*  Function that handles action     */
    dbyte  start_line;                  /*  Number of line after :do         */
    dbyte  end_line;                    /*  Number of line after :enddo      */
    dbyte  iteration;                   /*  Number of times through loop     */
    char   srcline      [LINE_MAX + 1]; /*  :do action line before parsing   */
    char   curline      [LINE_MAX + 1]; /*  :do action line after parsing    */
    char   name_symbol  [LINE_MAX + 1]; /*  $name symbol for do_block        */
    char   comma_symbol [LINE_MAX + 1]; /*  $comma symbol for do_block       */
    long   number_symbol;               /*  $number symbol for do_block      */
    long   offset_symbol;               /*  $offset symbol for do_block      */
    ROWT   row;                         /*  $row symbol for do_block         */
    int    char_nbr;                    /*  Parse index into curline         */
    struct DO_BLOCK_tag
           *parent;                     /*  Parent do_block, if any          */
} DO_BLOCK;

typedef struct IF_BLOCK_tag {
    long   start_pos;                   /*  Position of line after :if       */
    long   else_pos;                    /*  Position of line after :else     */
    long   end_pos;                     /*  Position of line after :endif    */
    dbyte  start_line;                  /*  Number of line after :if         */
    dbyte  else_line;                   /*  Number of line after :else       */
    dbyte  end_line;                    /*  Number of line after :endif      */
    char   srcline [LINE_MAX + 1];      /*  :if action line before parsing   */
    char   curline [LINE_MAX + 1];      /*  :if action line after parsing    */
    int    char_nbr;                    /*  Parse index into curline         */
    struct IF_BLOCK_tag
           *parent;                     /*  Parent if_block, if any          */
} IF_BLOCK;


#define CMAP_VALID       1              /*  Normal name token                */
#define CMAP_QUOTE       2              /*  Possible string delimiters       */
#define CMAP_FNAME       4              /*  File name string                 */
#define is_valid(ch)     ((byte) (cmap [(byte) (ch)] & CMAP_VALID) > 0)
#define is_quote(ch)     ((byte) (cmap [(byte) (ch)] & CMAP_QUOTE) > 0)
#define is_fname(ch)     ((byte) (cmap [(byte) (ch)] & CMAP_FNAME) > 0)

#define NULL_POS          -1L           /*  Null position for file pointers  */

#define WANT_ANY            0           /*  Options for get_next_token       */
#define WANT_STRING         1           /*                                   */
#define WANT_FILENAME       2           /*                                   */
#define WANT_NAME           3           /*                                   */

#define CV_NO               0           /*  Options for get_next_token       */
#define CV_LC               1           /*          and extract_token        */
#define CV_UC               2
                                        /*  Values for schema_format         */
#define LANG_NONE           0           /*    not defined yet                */
#define LANG_ANY            1           /*    schema is 0..255 free text     */
#define LANG_COBOL          2           /*    schema is 80-col COBOL         */

#define COBOL_WIDTH         80          /*  Width of COBOL source line       */

/*  Shared state, defined in lrcode.c                                        */
extern DO_BLOCK
    do_block;                           /*  Current do_block                 */
extern int
    do_block_level;                     /*  Current DO level; 0 = none       */
extern IF_BLOCK
    if_block;                           /*  Current if_block                 */
extern int
    if_block_level;                     /*  Current IF level; 0 = none       */
extern byte
    cmap [256];                         /*  Character classification tables  */
extern int
    feedback,                           /*  Feedback to calling program      */
    array_base,                         /*  Current value of array_base      */
    vectorcnt,                          /*  Number of action vectors         */
    name_case,                          /*  Case upper/lower of last token   */
    char_nbr,                           /*  Current read position in line    */
    schema_format;                      /*  Schema language format if known  */
extern size_t
    substr_from,                        /*  Substring specification          */
    substr_size;                        /*    from :substr action            */
extern dbyte
    line_nbr,                           /*  Input line nbr from schema file  */
    *transit,                           /*  Points to event list for state   */
    *vectors,                           /*  Points to list of action vectors */
    *actions;                           /*  Current action vector            */
extern char
    *filename,                          /*  Name of dialog file              */
    curline     [LINE_MAX + 1],         /*  Current line from schema         */
    srcline     [LINE_MAX + 1],         /*  Schema line before processing    */
    token       [LINE_MAX + 1],         /*  Token from current line          */
    local_file  [LR_FILENAMEMAX + 1],   /*  Name of schema, without path     */
    dialog_name [LR_FILENAMEMAX + 1],   /*  Name of dialog file              */
    source_name [LR_FILENAMEMAX + 1];   /*  Name of source file              */
extern lrnode
    *listhead,                          /*  Head of dialog list structure    */
    *do_loop_state,                     /*  Current state in :do state       */
    *do_loop_event,                     /*  Current event in :do event       */
    *do_loop_module;                    /*  Current module in :do event      */
extern lrstat
    *stats;                             /*  Pointer to stats block           */
extern FILE
    *schema,                            /*  Input file stream                */
    *output_stream;              /*  Generated code output file       */
extern ROWT
    *row_overflow;                      /*  First overflow row, if any       */
extern sym_tab
    *var_tab,                           /*  User-defined variables go here   */
    *int_tab;                           /*  Internal module names            */
extern symbol
    *std_array_base,                    /*  Base for generated tables        */
    *std_author,                        /*  Value of -author option          */
    *std_cob_comment,                   /*  Comment text for COBOL output    */
    *std_comma_before,                  /*  Value for $comma if not last     */
    *std_comma_last,                    /*  Value for $comma when last       */
    *std_comment_ind,                   /*  Comment indicator in schema      */
    *std_defaults,                      /*  Defaults state number            */
    *std_included,                      /*  Number of lines :included        */
    *std_module_line,                   /*  Format of module header line     */
    *std_module_name,                   /*  Original module name             */
    *std_next_state,                    /*  Name of next state               */
    *std_number_fmt,                    /*  Format for $number field         */
    *std_out_count,                     /*  Output line number               */
    *std_overflow,                      /*  Overflow rows, 0=no 1=yes        */
    *std_row_after,                     /*  Format of further items in $row  */
    *std_row_clean,                     /*  Clean-up overflow rows, 1=yes    */
    *std_row_first,                     /*  Format of first item in $row     */
    *std_row_null,                      /*  Value for 'hole' in $row         */
    *std_row_width,                     /*  Max. space for $row in source    */
    *std_run_away,                      /*  Do loop run_away counter         */
    *std_schema,                        /*  Name of schema file              */
    *std_stub_before,                   /*  Line before stub header          */
    *std_stub_between,                  /*  For body of stub header          */
    *std_stub_first,                    /*  At start of stub header          */
    *std_stub_last,                     /*  At end of stub header            */
    *std_stub_width,                    /*  Width of stub line               */
    *std_style,                         /*  Current style setting            */
    *std_vectors;                       /*  Number of action vectors         */

/*  :do action handlers, defined in lrhdlr.c                                 */
void handler_for_do_action   (void);
void handler_for_do_event    (void);
void handler_for_do_module   (void);
void handler_for_do_nextst   (void);
void handler_for_do_state    (void);
void handler_for_do_vector   (void);
void handler_for_do_overflow (void);
void handler_for_do_while    (void);
void handler_for_do_stubs    (void);

/*  Defined in lrcode.c, used by lrhdlr.c                                    */
void    lr_set_ok               (void);
int     lr_is_ok                (void);
int     lr_error_code           (void);
void    lr_raise_error          (void);
char   *get_next_token          (int type, int case_convert);
void    syntax_error            (int exception, int msgid, ...);
void    preformat_line_if_reqd  (char *curline);
FILE   *open_extend             (char *filename);
void    write_output_line       (char *line);
int     eval_condition          (char *line);

/*  Defined in lrhdlr.c, used by lrcode.c                                    */
void    clear_row_parts         (void);
char   *row_format              (int row_index);
int     row_field               (int row_value);
ROWT   *cat_token_to_row        (ROWT *row, char *token);
void    check_name_length       (char *name, char *type);

#endif
