using Comp305Project.Models;
using Microsoft.AspNetCore.Mvc;
using System.Linq.Expressions;

namespace Comp305Project.Controllers
{
    [ApiController]
    [Route("api/[controller]")]
    public class ProductController : ControllerBase
    {
        //get all items within product table
        [HttpGet("[action]")]
        public IActionResult getItems()
        {
            try
            {
                using (MyContext db = new MyContext())
                {
                    List<ProductModel> products = db.Product.ToList(); // routes to the list of the items within products
                    return new ObjectResult(products); // returns
                }
            }
            catch (Exception e)
            {
                Console.WriteLine("Error message " + e.Message + ", stack trace" + e.StackTrace);
                return BadRequest(e.Message);   // logs the errors and prints them to the console
            }   
        }
       

        [HttpPost("[action]")]
        public async Task<IActionResult> PostItems([FromBody] ProductModel value)
        {
            try
            {
                /*
                    public string? Name { get; set; }
                    public string? Description { get; set; }
                    public double? Price { get; set; }
                    public int? Stock { get; set; }
                    public DateTime dateAdded { get; set; }
                    public DateTime dateUpdated { get; set; }
                */
                using (MyContext db = new MyContext())
                {
                    ProductModel model = new ProductModel();

                    model.Name = value.Name;
                    model.Description = value.Description;
                    model.Price = value.Price;
                    model.Stock = value.Stock;
                    model.dateAdded = DateTime.Now;
                    model.dateUpdated = DateTime.Now;   
                    
                    db.Product.Add(model);
                    await db.SaveChangesAsync();

                    return new ObjectResult(model);
                }
            }
            catch (Exception e)
            {
                Console.WriteLine("Error message " + e.Message + ", stack trace" + e.StackTrace);
                return BadRequest(e.Message);   // logs the errors and prints them to the console
            }
        }


    }
}
